"""CDE 滚动更新 run 模块

提供 run 入口及 asyncio.gather 并发逻辑：
1. 加载配置和初始化
2. 数据库初始化（可选）
3. 初始化更新位置
4. 计算更新范围
5. 执行下载
6. 结果汇总和统计

该模块负责协调整个滚动更新流程，包括配置加载、任务分配和结果统计。
"""

import asyncio
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, List, Tuple

from constants import APP_NAME
from database.db import initialize_database_and_table
from playwright.async_api import async_playwright

from common.log import remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from utils.browser import get_trial_total_count_async
from utils.config import extract_browser_config, load_update_config
from utils.status import read_update_status, write_update_status

from .task import task


async def _run_async(logger: Any, config: ConfigParser) -> Dict[str, Any]:
    """CDE 滚动更新异步主流程

    执行流程：
    1. 加载配置和初始化
    2. 数据库初始化（可选）
    3. 初始化更新位置
    4. 计算更新范围
    5. 执行下载
    6. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    cfg = load_update_config(config)
    browser_config = extract_browser_config(config)
    browser_config["max_refresh_retries"] = config.getint("scraper", "max_refresh_retries", fallback=5)

    # 记录配置信息
    logger.info("  任务名称: %s", cfg["name"])
    logger.info(
        "  浏览器配置: headless=%s, viewport=%dx%d, timeout=%dms",
        browser_config.get("headless"),
        browser_config.get("viewport_width"),
        browser_config.get("viewport_height"),
        browser_config.get("page_timeout"),
    )
    logger.info("  目标URL: %s", "http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml")
    logger.info("  并发数: %d", cfg["thread_count"])
    logger.info("  保存目录: %s", cfg["save_dir"])
    logger.info("  最大记录数: %d", cfg["max_count"])
    logger.info("  增长系数: %.2f", cfg.get("growth_factor", 1.2))
    logger.info("  文件批量保存条数: %d", cfg.get("file_batch_size", 100))
    logger.info("  状态文件: %s", cfg["status_file"])
    logger.info("-" * 60)

    # 步骤2: 获取总记录数
    # TODO 其实可以把获取总记录数存起来，下次再获取总是的时候计数差值，就可以精准的计数结束个数
    logger.info("步骤2: 获取总记录数")

    total_records = await get_trial_total_count_async(browser_config, logger)
    if total_records <= 0:
        logger.error("  获取总记录数失败，任务终止")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("  获取总记录数成功: %d", total_records)
    logger.info("-" * 60)

    # 步骤3: 数据库初始化（可选）
    logger.info("步骤3: 数据库初始化")

    try:
        database_path_str = config.get("database", "database_path", fallback="").strip()
        create_if_not_exists = config.getboolean("database", "create_if_not_exists", fallback=True)
        use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
        busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)
    except Exception as e:
        logger.warning("数据库配置解析失败，使用默认值: %s", e)
        database_path_str = ""
        create_if_not_exists = True
        use_wal_mode = True
        busy_timeout_ms = 30000

    if database_path_str:
        try:
            path_resolved = initialize_database_and_table(
                logger,
                Path(database_path_str),
                create_if_not_exists=create_if_not_exists,
                use_wal_mode=use_wal_mode,
                busy_timeout_ms=busy_timeout_ms,
            )
            logger.info("  数据库初始化成功，路径=%s", path_resolved)
            logger.info("  WAL模式: %s", use_wal_mode)
        except RuntimeError as e:
            logger.error("  数据库初始化失败: %s", e)
            return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    else:
        logger.info("  跳过数据库初始化")
    logger.info("-" * 60)

    # 步骤4: 初始化更新位置
    logger.info("步骤4: 初始化更新位置")

    raw_last_updated_count = read_update_status(cfg["status_file"], logger)
    max_count = cfg["max_count"]
    growth_factor = cfg.get("growth_factor", 1.2)

    if raw_last_updated_count is None:
        logger.info("  最后更新的个数为空，使用总记录数")
        last_updated_count = total_records
        logger.info("  设置为最后更新的个数: %d", last_updated_count)
    else:
        logger.info("  读取最后更新的个数: %d", raw_last_updated_count)
        # 应用增长系数，但不能超过总记录数
        adjusted_count = int(raw_last_updated_count * growth_factor)
        if adjusted_count > total_records:
            logger.info("  应用增长系数后 (%d * %.2f = %d) 超过总记录数 (%d)，限制为总记录数", raw_last_updated_count, growth_factor, adjusted_count, total_records)
            last_updated_count = total_records
        else:
            last_updated_count = adjusted_count
            logger.info("  应用增长系数: %d * %.2f = %d", raw_last_updated_count, growth_factor, last_updated_count)
    logger.info("-" * 60)

    # 步骤5: 计算更新范围
    logger.info("步骤5: 计算更新范围")

    start_count = last_updated_count - max_count
    end_count = last_updated_count

    if start_count < 1:
        start_count = 1
        end_count = last_updated_count
        logger.info("  起始个数 < 1，调整为起始个数 = 1，结束个数 = %d", end_count)
    else:
        logger.info("  起始个数 = %d，结束个数 = %d", start_count, end_count)

    # CDE：gotopage(n) 即第 n 条记录详情，因此页码范围=记录范围
    start_page = start_count
    end_page = end_count

    logger.info("  记录范围: [%d-%d]", start_count, end_count)
    logger.info("  页码范围: [%d-%d]（页码=记录序号）", start_page, end_page)
    logger.info("-" * 60)

    # 步骤6: 执行下载
    logger.info("步骤6: 执行下载")

    save_dir_path = Path(cfg["save_dir"])
    save_dir_path.mkdir(parents=True, exist_ok=True)

    # 步骤5.1：计算线程处理范围（按 thread_count 对“记录/页码范围”切分）
    total_pages = end_page - start_page + 1
    task_ranges: List[Tuple[int, int]] = split_tasks(total_pages, cfg["thread_count"], start_index=start_page)

    logger.info("  并发数(thread_count): %d", cfg["thread_count"])
    logger.info("  本轮处理页数(=记录数): %d", total_pages)
    logger.info("  线程任务数: %d", len(task_ranges))
    logger.info("  线程任务分配:")
    for i, (ps, pe) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: start_page=%d, end_page=%d", i, ps, pe)
    logger.info("-" * 60)

    remove_console_handlers(logger)
    total_processed = 0
    total_success = 0
    total_error = 0

    try:
        logger.info("  开始执行下载任务...")
        async with async_playwright() as playwright:
            # 创建任务协程
            coros = [
                task(
                    task_start_page,
                    task_end_page,
                    "http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml",
                    browser_config,
                    save_dir_path,
                    logger,
                    playwright,
                    position=i,
                    file_batch_size=cfg.get("file_batch_size", 100),
                )
                for i, (task_start_page, task_end_page) in enumerate(task_ranges)
            ]

            # 并发执行任务
            logger.info("  启动 %d 个并发任务", len(coros))
            results = await asyncio.gather(*coros, return_exceptions=True)

            # 处理任务结果
            logger.info("  任务执行完成，开始处理结果...")
            for i, res in enumerate(results):
                task_start_page, task_end_page = task_ranges[i]
                if isinstance(res, Exception):
                    logger.error("任务 [%d-%d] 执行异常: %s", task_start_page, task_end_page, res, exc_info=True)
                    total_error += task_end_page - task_start_page + 1
                elif isinstance(res, dict):
                    # res 是 Dict[str, int] 类型
                    processed = res.get("processed", 0)
                    success = res.get("success", 0)
                    error = res.get("error", 0)
                    total_processed += processed
                    total_success += success
                    total_error += error
                    logger.info(
                        "任务 [%d-%d]: 处理=%d, 成功=%d, 失败=%d",
                        task_start_page,
                        task_end_page,
                        processed,
                        success,
                        error,
                    )
                else:
                    logger.warning("任务 [%d-%d] 返回了未知类型的结果: %s", task_start_page, task_end_page, type(res))
                    total_error += task_end_page - task_start_page + 1
    finally:
        restore_handlers_from_config(logger, config, clear_all=False)

    logger.info("-" * 60)

    # 步骤7: 结果汇总和统计
    logger.info("步骤7: 结果汇总和统计")

    logger.info("  总处理页数: %d", total_processed)
    logger.info("  成功页数: %d", total_success)
    logger.info("  失败页数: %d", total_error)
    if total_processed > 0:
        success_rate = (total_success / total_processed) * 100
        logger.info("  成功率: %.2f%%", success_rate)

    # 更新状态文件：如果下载成功，更新最后更新的个数
    if total_success > 0:
        # 根据文档示例：
        # - 第一轮：起始 25381，结束 33381；完成后将 25380 写入配置文件
        # - 第二轮：起始 17380，结束 25380
        # 说明：如果所有页都成功，更新为起始个数减1（表示下次从 start_count - 1 开始）
        if total_error == 0 and total_success == total_pages:
            # 所有页都成功，更新为起始个数减1
            new_last_updated_count = start_count - 1
            write_update_status(cfg["status_file"], new_last_updated_count, logger)
            logger.info("  所有页面下载成功，状态文件已更新，新的最后更新个数: %d", new_last_updated_count)
        else:
            # 部分成功，不更新状态文件，下次继续从相同位置开始
            logger.warning(
                "  部分页面下载成功（%d/%d），不更新状态文件，下次继续从相同位置开始",
                total_success,
                total_pages,
            )
    else:
        logger.warning("  没有成功下载的页面，跳过状态文件更新")

    return {
        "ok": total_error == 0,
        "total": total_processed,
        "inserted": total_success,
        "skipped": 0,
        "error": total_error,
    }


def run(logger: Any, config: ConfigParser) -> Dict[str, Any]:
    """CDE 滚动更新 run 入口函数

    协调整个滚动更新流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行滚动更新任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 获取任务名称
    task_name = config.get("update", "name", fallback="滚动更新")
    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    # 执行滚动更新任务
    result = asyncio.run(_run_async(logger, config))

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result
