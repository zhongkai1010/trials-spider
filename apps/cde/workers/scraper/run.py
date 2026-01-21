"""CDE 数据抓取 run 模块

提供 run 入口及 asyncio.gather 并发逻辑：加载配置 -> 初始化数据库(可选) -> 获取总页数 -> 分配任务 -> 抓取完成 -> 缺失文件比对(可选) -> 返回统计。
"""

import asyncio
from pathlib import Path
from typing import Any, Dict

from configparser import ConfigParser
from playwright.async_api import async_playwright

from common.log import remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks

from utils.browser import get_total_pages_async
from utils.config import load_scraper_config
from utils.database import (
    initialize_database_and_table,
    log_missing_files_to_cde_trials_deletion_log,
)

from .task import task


async def _run_async(logger: Any, config: ConfigParser) -> Dict[str, Any]:
    """CDE 数据抓取异步主流程：加载配置 -> 初始化数据库(可选) -> 获取总页数 -> 分配任务 -> 抓取完成 -> 缺失文件比对(可选) -> 返回统计。"""
    cfg = load_scraper_config(config)

    logger.info("步骤1: 加载配置")
    logger.info(
        "  浏览器配置: headless=%s, viewport=%dx%d, timeout=%dms",
        cfg.browser_config.get("headless"),
        cfg.browser_config.get("viewport_width"),
        cfg.browser_config.get("viewport_height"),
        cfg.browser_config.get("page_timeout"),
    )
    logger.info("  目标URL: %s", cfg.url)
    logger.info("  并发数: %d", cfg.thread_count)
    logger.info("  保存目录: %s", cfg.save_dir)
    logger.info("  处理最大页数: %d（-1 表示动态获取）", cfg.max_pages)

    try:
        database_path_str = config.get("database", "database_path", fallback="").strip()
        create_if_not_exists = config.getboolean(
            "database", "create_if_not_exists", fallback=True
        )
        use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
    except Exception:
        database_path_str = ""
        create_if_not_exists = True
        use_wal_mode = True
    if database_path_str:
        try:
            path_resolved = initialize_database_and_table(
                logger,
                Path(database_path_str),
                create_if_not_exists=create_if_not_exists,
                use_wal_mode=use_wal_mode,
            )
            logger.info("步骤2: 初始化数据库，数据库路径=%s", path_resolved)
        except RuntimeError as e:
            logger.error("步骤2失败: %s", e)
            return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if cfg.max_pages == -1:
        total_pages = await get_total_pages_async(cfg.url, cfg.browser_config, logger)
    else:
        total_pages = cfg.max_pages
    if total_pages <= 0:
        logger.error("步骤3失败: 无法获取总页数，任务终止")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("步骤3: 获取总页数，总页数=%d", total_pages)

    task_ranges = split_tasks(total_pages, cfg.thread_count, start_index=1)
    logger.info(
        "步骤4: 分配任务，并发数=%d，总页数=%d，任务数=%d",
        cfg.thread_count,
        total_pages,
        len(task_ranges),
    )

    save_dir_path = Path(cfg.save_dir)
    remove_console_handlers(logger)
    total_processed = 0
    total_success = 0
    total_error = 0

    try:
        async with async_playwright() as playwright:
            coros = [
                task(
                    start_page,
                    end_page,
                    cfg.url,
                    cfg.browser_config,
                    save_dir_path,
                    logger,
                    playwright,
                    position=i,
                )
                for i, (start_page, end_page) in enumerate(task_ranges)
            ]
            results = await asyncio.gather(*coros, return_exceptions=True)

            for i, res in enumerate(results):
                if isinstance(res, dict):
                    total_processed += res["processed"]
                    total_success += res["success"]
                    total_error += res["error"]
                else:
                    start_page, end_page = task_ranges[i]
                    total_error += end_page - start_page + 1
                    logger.error(
                        "步骤5: 任务 [%d-%d] 执行失败，错误: %s",
                        start_page,
                        end_page,
                        res,
                        exc_info=True,
                    )
    finally:
        restore_handlers_from_config(logger, config, clear_all=False)

    logger.info(
        "步骤5: 抓取完成，总处理=%d，成功=%d，失败=%d",
        total_processed,
        total_success,
        total_error,
    )

    if cfg.max_pages == -1:
        try:
            database_path = config.get("database", "database_path", fallback="")
        except Exception:
            database_path = ""
        if database_path:
            try:
                n = log_missing_files_to_cde_trials_deletion_log(
                    database_path, save_dir_path, logger=logger
                )
                if n > 0:
                    logger.info(
                        "步骤6: 缺失文件比对，cde_trials 中 %d 条在 save_dir 无对应文件，已写入 cde_trials_deletion_log",
                        n,
                    )
            except Exception as e:
                logger.warning(
                    "步骤6失败: 缺失文件比对或写入 cde_trials_deletion_log 失败: %s",
                    e,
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
    """CDE 数据抓取 run：加载配置 -> 初始化数据库(可选) -> 获取总页数 -> 分配任务 -> 抓取完成 -> 返回统计。"""
    return asyncio.run(_run_async(logger, config))
