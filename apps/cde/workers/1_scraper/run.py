"""CDE 数据抓取 run 模块

提供 run 入口及 asyncio.gather 并发逻辑：
1. 加载配置和初始化
2. 获取总页数
3. 任务分配
4. 并发执行抓取任务
5. 结果汇总和统计

该模块负责协调整个数据抓取流程，包括配置加载、任务分配和结果统计。
"""

import asyncio
import logging
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from playwright.async_api import async_playwright

from common.browser import browser_config_from_config
from common.file import write_status_value
from common.log import (
    load_log_config,
    remove_console_handlers,
    restore_handlers_from_config,
)
from common.thread import split_tasks
from common.worker import worker_run_async
from utils.browser import get_trial_total_items
from utils.config import load_scraper_config

from .task import task

# CDE 临床试验数据查询入口 URL（固定值）
CDE_TARGET_URL = "http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml"


async def _run_async(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """CDE 数据抓取异步主流程

    执行流程：
    1. 加载配置和初始化
    2. 获取总页数
    3. 任务分配
    4. 并发执行抓取任务
    5. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # region 步骤1: 加载配置和初始化
    logger.info("步骤1: 初始化配置")
    try:
        scraper_config = load_scraper_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)
    # endregion

    # 步骤2: 获取总页数
    logger.info("步骤2: 初始化浏览器配置，并获取总个数")

    try:
        browser_config = browser_config_from_config(config)
        logger.info("  浏览器配置:")
        logger.info("    headless: %s", browser_config.headless)
        logger.info("    slow_mo: %d", browser_config.slow_mo)
        logger.info("    page_timeout: %d ms", browser_config.page_timeout)
        logger.info("    viewport: %d x %d", browser_config.viewport_width, browser_config.viewport_height)
        logger.info("    locale: %s", browser_config.locale)
        logger.info("    timezone: %s", browser_config.timezone)
        logger.info("    permissions: %s", browser_config.permissions)
        ua = browser_config.user_agent or ""
        logger.info("    user_agent: %s", ua[:80] + "..." if len(ua) > 80 else ua)
        logger.info("    geolocation: %s", browser_config.geolocation)

        logger.info("  正在获取总记录数...")
        total_items = await get_trial_total_items(browser_config, logger)
        logger.info("  总记录数获取成功: %d", total_items)

        handle_total_items = scraper_config.max_pages
        if scraper_config.max_pages == -1:
            handle_total_items = total_items
            logger.info("  配置为动态获取总记录数，使用总记录数: %d", handle_total_items)
        else:
            logger.info("  使用配置的最大页数: %d", handle_total_items)

        if handle_total_items <= 0:
            logger.error("  获取总页数失败，任务终止")
            return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    except Exception as e:
        logger.error("  初始化浏览器配置，并获取总个数失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # 步骤3: 任务分配
    logger.info("步骤3: 任务分配")

    task_ranges: List[Tuple[int, int]] = split_tasks(handle_total_items, scraper_config.thread_count, start_index=1)
    logger.info("  并发数: %d", scraper_config.thread_count)
    logger.info("  处理总个数: %d", handle_total_items)
    logger.info("  任务数: %d", len(task_ranges))
    logger.info("  任务分配:")
    for i, (start_page, end_page) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: start_page=%d, end_page=%d", i, start_page, end_page)
    logger.info("-" * 60)

    # 步骤4: 并发执行抓取任务
    logger.info("步骤4: 并发执行抓取任务")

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
                    scraper_config,
                    browser_config,
                    total_items,
                    logger,
                    playwright=playwright,
                    position=i,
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
        log_config = load_log_config(config, section)
        log_config.clear_all = False
        if scraper_config.log_filename:
            log_config.log_filename = scraper_config.log_filename
        restore_handlers_from_config(logger, log_config)

    # 步骤5: 重置滚动更新状态统计（仅在全量抓取模式下）
    logger.info("步骤5: 重置滚动更新状态统计")

    if scraper_config.max_pages == -1:
        status_file_path = (
            Path(scraper_config.status_file)
            if scraper_config.status_file
            else Path("D:/projects/spider-trials/data/cde/update_status.json")
        )
        logger.info("  使用状态文件: %s", status_file_path)
        write_status_value(
            status_file=status_file_path,
            key="last_updated_count",
            value=0,
            logger=logger,
            desc="最后更新的个数",
        )
    else:
        logger.info("  当前为限制页数模式(max_pages=%d)，跳过状态重置", scraper_config.max_pages)

    logger.info("-" * 60)

    # 步骤6: 结果汇总和统计
    logger.info("步骤6: 结果汇总和统计")

    logger.info("  总处理页数: %d", total_processed)
    logger.info("  成功页数: %d", total_success)
    logger.info("  失败页数: %d", total_error)
    logger.info(
        "  成功率: %.2f%%",
        (total_success / total_processed * 100) if total_processed > 0 else 0,
    )

    return {
        "ok": True,
        "total": handle_total_items,
        "inserted": total_success,
        "skipped": 0,
        "error": total_error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    return worker_run_async(section, config, run_func=_run_async, logger=logger)
