"""CDE 数据抓取 run 模块

提供 run 入口及 asyncio.gather 并发逻辑：
1. 加载配置和初始化
2. 数据库初始化（可选）
3. 获取总页数
4. 任务分配
5. 并发执行抓取任务
6. 结果汇总和统计

该模块负责协调整个数据抓取流程，包括配置加载、任务分配和结果统计。
"""

import asyncio
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, List, Tuple

from common.log import remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from constants import APP_NAME
from database.db import initialize_database_and_table
from playwright.async_api import async_playwright
from utils.browser import get_trial_total_count_async
from utils.config import load_scraper_config
from utils.status import write_status_value

from .task import task

# CDE 临床试验数据查询入口 URL（固定值）
CDE_TARGET_URL = "http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml"


async def _run_async(logger: Any, config: ConfigParser) -> Dict[str, Any]:
    """CDE 数据抓取异步主流程

    执行流程：
    1. 加载配置和初始化
    2. 数据库初始化（可选）
    3. 获取总页数
    4. 任务分配
    5. 并发执行抓取任务
    6. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    cfg = load_scraper_config(config)

    # 记录配置信息
    logger.info("  任务名称: %s", cfg.name)
    logger.info(
        "  浏览器配置: headless=%s, viewport=%dx%d, timeout=%dms",
        cfg.browser_config.get("headless"),
        cfg.browser_config.get("viewport_width"),
        cfg.browser_config.get("viewport_height"),
        cfg.browser_config.get("page_timeout"),
    )
    logger.info("  目标URL: %s", CDE_TARGET_URL)
    logger.info("  并发数: %d", cfg.thread_count)
    logger.info("  保存目录: %s", cfg.save_dir)
    logger.info("  处理最大页数: %d（-1 表示动态获取）", cfg.max_pages)
    logger.info("  文件批量保存条数: %d", cfg.file_batch_size)
    logger.info("-" * 60)

    # 步骤2: 数据库初始化（可选）
    logger.info("步骤2: 数据库初始化")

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

    # 步骤3: 获取总页数
    logger.info("步骤3: 获取总页数")

    if cfg.max_pages == -1:
        logger.info("  动态获取总页数...")
        total_pages = await get_trial_total_count_async(cfg.browser_config, logger)
    else:
        logger.info("  使用配置的最大页数: %d", cfg.max_pages)
        total_pages = cfg.max_pages

    if total_pages <= 0:
        logger.error("  获取总页数失败，任务终止")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("  总页数获取成功: %d", total_pages)
    logger.info("-" * 60)

    # 步骤4: 任务分配
    logger.info("步骤4: 任务分配")

    task_ranges: List[Tuple[int, int]] = split_tasks(total_pages, cfg.thread_count, start_index=1)
    logger.info("  并发数: %d", cfg.thread_count)
    logger.info("  总页数: %d", total_pages)
    logger.info("  任务数: %d", len(task_ranges))
    logger.info("  任务分配:")
    for i, (start_page, end_page) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: start_page=%d, end_page=%d", i, start_page, end_page)
    logger.info("-" * 60)

    # 步骤5: 并发执行抓取任务
    logger.info("步骤5: 并发执行抓取任务")

    save_dir_path = Path(cfg.save_dir)
    remove_console_handlers(logger)
    total_processed = 0
    total_success = 0
    total_error = 0

    try:
        logger.info("  开始执行抓取任务...")
        async with async_playwright() as playwright:
            # 创建任务协程
            coros = [
                task(
                    start_page,
                    end_page,
                    CDE_TARGET_URL,
                    cfg.browser_config,
                    save_dir_path,
                    logger,
                    playwright,
                    position=i,
                    file_batch_size=cfg.file_batch_size,
                )
                for i, (start_page, end_page) in enumerate(task_ranges)
            ]

            # 并发执行任务
            logger.info("  启动 %d 个并发任务", len(coros))
            results = await asyncio.gather(*coros, return_exceptions=True)

            # 处理任务结果
            logger.info("  任务执行完成，开始处理结果...")
            for i, res in enumerate(results):
                start_page, end_page = task_ranges[i]
                if isinstance(res, dict):
                    processed = res.get("processed", 0)
                    success = res.get("success", 0)
                    error = res.get("error", 0)
                    total_processed += processed
                    total_success += success
                    total_error += error
                    logger.info(
                        "  任务 [%d-%d] 执行完成: 处理=%d, 成功=%d, 失败=%d",
                        start_page,
                        end_page,
                        processed,
                        success,
                        error,
                    )
                else:
                    # 任务执行异常
                    task_error_count = end_page - start_page + 1
                    total_error += task_error_count
                    logger.error(
                        "  任务 [%d-%d] 执行失败: %s",
                        start_page,
                        end_page,
                        res,
                        exc_info=True,
                    )

        logger.info("-" * 60)
    finally:
        # 恢复控制台 / 文件 handler 时，继续使用 scraper 节点里的 log_filename
        worker_log_filename = config.get("scraper", "log_filename", fallback=None)
        if worker_log_filename is not None:
            worker_log_filename = worker_log_filename.strip() or None
        restore_handlers_from_config(
            logger,
            config,
            clear_all=False,
            log_filename_override=worker_log_filename,
        )

    # 步骤6: 重置滚动更新状态统计（仅在全量抓取模式下）
    logger.info("步骤6: 重置滚动更新状态统计")

    if cfg.max_pages == -1:
        status_file = (
            Path(cfg.status_file)
            if cfg.status_file
            else Path(
                "D:/projects/trials-spider/data/cde/update_status.json",
            )
        )
        logger.info("  使用状态文件: %s", status_file)
        write_status_value(
            status_file=status_file,
            key="last_updated_count",
            value=0,
            logger=logger,
            desc="最后更新的个数",
        )
    else:
        logger.info("  当前为限制页数模式(max_pages=%d)，跳过状态重置", cfg.max_pages)

    logger.info("-" * 60)

    # 步骤7: 结果汇总和统计
    logger.info("步骤7: 结果汇总和统计")

    logger.info("  总处理页数: %d", total_processed)
    logger.info("  成功页数: %d", total_success)
    logger.info("  失败页数: %d", total_error)
    logger.info(
        "  成功率: %.2f%%",
        (total_success / total_processed * 100) if total_processed > 0 else 0,
    )

    return {
        "ok": True,
        "total": total_pages,
        "inserted": total_success,
        "skipped": 0,
        "error": total_error,
    }


def run(
    logger: Any,
    config: ConfigParser,
) -> Dict[str, Any]:
    """CDE 数据抓取 run 入口函数

    协调整个数据抓取流程，包括：
    1. 记录任务开始日志
    2. 调用异步主流程执行抓取任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 获取任务名称
    task_name = config.get("scraper", "name", fallback="数据抓取")
    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    # 执行异步抓取任务
    result = asyncio.run(_run_async(logger, config))

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result
