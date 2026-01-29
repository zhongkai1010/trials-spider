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
import logging
from pathlib import Path
from typing import Any, Dict, List, Tuple

from common.log import (
    get_log_config_from_config,
    remove_console_handlers,
    restore_handlers_from_config,
)
from common.thread import split_tasks
from common.constants import (
    WORKER_FILE_BATCH_SIZE,
    WORKER_LOG_FILENAME,
    WORKER_MAX_PAGES,
    WORKER_MAX_REFRESH_RETRIES,
    WORKER_SAVE_DIR,
    WORKER_STATUS_FILE,
    WORKER_THREAD_COUNT,
)
from common.config import get_config_worker_name
from common.worker import run_with_database
from database.db import create_cde_trials_table
from playwright.async_api import async_playwright
from utils.browser import get_trial_total_count_async

from utils.status import write_status_value

from .task import task

# CDE 临床试验数据查询入口 URL（固定值）
CDE_TARGET_URL = "http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml"


async def _run_async(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
    init_database: bool = True,
) -> Dict[str, Any]:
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
    logger.info("步骤1: 初始化配置")
    try:
        log_config = get_log_config_from_config(config, section)
        name = get_config_worker_name(section, config)
        log_filename = config.get(section, WORKER_LOG_FILENAME, fallback=f"{section}_log.log")
        max_refresh_retries = config.getint(section, WORKER_MAX_REFRESH_RETRIES, fallback=5)
        thread_count = config.getint(section, WORKER_THREAD_COUNT, fallback=10)
        file_batch_size = config.getint(section, WORKER_FILE_BATCH_SIZE, fallback=100)
        max_pages = config.getint(section, WORKER_MAX_PAGES, fallback=-1)
        save_dir = config.get(section, WORKER_SAVE_DIR, fallback="")
        status_file = config.get(section, WORKER_STATUS_FILE, fallback="")

        logger.info("  任务名称: %s", name)
        logger.info("  日志文件名: %s", log_filename)
        logger.info("  最大刷新重试次数: %d", max_refresh_retries)
        logger.info("  并发数: %d", thread_count)
        logger.info("  文件批量保存条数: %d", file_batch_size)
        logger.info("  保存目录: %s", save_dir)
        logger.info("  处理最大页数: %d（-1 表示动态获取）", max_pages)
        logger.info("  状态文件: %s", status_file)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # 步骤2: 数据库初始化（可选）
    logger.info("步骤2: 初始化数据库")

    try:
        if init_database:
            run_with_database(config, [create_cde_trials_table], logger)
        else:
            logger.info("  跳过初始化数据库")
    except Exception as e:
        logger.error("  初始化数据库失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # 步骤3: 获取总页数
    logger.info("步骤3: 获取总个数")

    if max_pages == -1:
        logger.info("  动态获取总个数...")
        total_pages = await get_trial_total_count_async(cfg.browser_config, logger)
    else:
        logger.info("  使用配置的最大页数: %d", max_pages)
        total_pages = max_pages

    if total_pages <= 0:
        logger.error("  获取总页数失败，任务终止")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("  总页数获取成功: %d", total_pages)
    logger.info("-" * 60)

    # 步骤4: 任务分配
    logger.info("步骤4: 任务分配")

    task_ranges: List[Tuple[int, int]] = split_tasks(total_pages, thread_count, start_index=1)
    logger.info("  并发数: %d", thread_count)
    logger.info("  总页数: %d", total_pages)
    logger.info("  任务数: %d", len(task_ranges))
    logger.info("  任务分配:")
    for i, (start_page, end_page) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: start_page=%d, end_page=%d", i, start_page, end_page)
    logger.info("-" * 60)

    # 步骤5: 并发执行抓取任务
    logger.info("步骤5: 并发执行抓取任务")

    save_dir_path = Path(save_dir)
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
            log_config,
        )

    # 步骤6: 重置滚动更新状态统计（仅在全量抓取模式下）
    logger.info("步骤6: 重置滚动更新状态统计")

    if max_pages == -1:
        status_file = (
            Path(status_file)
            if status_file
            else Path(
                "D:/projects/spider-trials/data/cde/update_status.json",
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
        logger.info("  当前为限制页数模式(max_pages=%d)，跳过状态重置", max_pages)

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
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
    init_database: bool = True,
) -> Dict[str, Any]:
    """CDE 数据抓取 run 入口函数

    协调整个数据抓取流程，包括：
    1. 记录任务开始日志
    2. 调用异步主流程执行抓取任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        section: 配置节点名称
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True

    Returns:
        包含执行结果统计的字典
    """
    # 获取任务名称
    name = get_config_worker_name(section, config)

    # 记录任务开始日志
    logger.info(f"[{name}] 开始执行")
    logger.info("-" * 60)

    # 执行异步抓取任务
    result = asyncio.run(_run_async(section, config, logger, init_database))

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{name}] 结束执行")

    return result
