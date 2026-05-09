"""CDE 勘误 / 错误处理 run 模块

提供 run 入口及主流程逻辑：
1. 加载配置和初始化
2. 获取总记录数
3. 获取下载目录状态文件
4. 解析 download_dir、计算缺失页码并打印
5. 并发执行任务，按缺失页码下载到 download_dir
6. 结果汇总和统计
"""

import logging
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, Optional

from playwright.async_api import async_playwright

from apps.cde_trial.constants import LAST_UPDATED_COUNT_KEY, TOTAL_ITEMS_KEY
from apps.cde_trial.utils.browser import get_trial_total_items
from common.file import read_status_value
from common.log import (
    remove_console_handlers,
    restore_handlers_form_section,
)
from common.worker import worker_run_async
from utils.config import load_erratum_config
from utils.file import parse_download_dir_files

from .task import task


async def _run_async(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """CDE 勘误异步主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 初始化配置")

    try:
        erratum_config = load_erratum_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 获取总记录数

    logger.info("步骤2: 获取总记录数")

    total_items = await get_trial_total_items(erratum_config.target_url, erratum_config, logger)
    if total_items <= 0:
        logger.error("  获取当前总记录数失败,任务终止")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("  当前总记录数获取成功: %d", total_items)

    logger.info("-" * 60)

    # endregion

    # region 步骤3: 获取下载目录状态文件

    logger.info("步骤3: 获取下载目录状态文件")

    status_file_path = Path(erratum_config.download_dir) / erratum_config.status_file

    last_updated_count = read_status_value(
        status_file_path,
        LAST_UPDATED_COUNT_KEY,
        logger,
        "最后更新的记录个数",
    )

    if last_updated_count is None or last_updated_count != 0:
        logger.info(
            "  last_updated_count = %s（仅当 = 0 时执行勘误），跳过本 worker",
            last_updated_count if last_updated_count is not None else "缺失",
        )
        logger.info("-" * 60)
        return {
            "ok": True,
            "total": 0,
            "inserted": 0,
            "skipped": 0,
            "error": 0,
        }
    else:
        logger.info("  最后更新记录个数: %d", last_updated_count)

    last_total_items = read_status_value(
        status_file_path,
        TOTAL_ITEMS_KEY,
        logger,
        "历史总记录数",
    )
    if last_total_items is None:
        logger.info("  历史总记录数: 无")
        return {
            "ok": True,
            "total": 0,
            "inserted": 0,
            "skipped": 0,
            "error": 0,
        }
    logger.info("  历史总记录数: %d", last_total_items)

    diff_items = total_items - last_total_items
    if diff_items > 0:
        logger.info("  总记录数增加了 %d 条", diff_items)
    else:
        logger.info("  总记录数减少了 %d 条", diff_items)

    logger.info("-" * 60)

    # endregion

    # region 步骤4: 解析 download_dir、计算缺失页码并下载

    logger.info("步骤4: 按总记录数计算缺失页码")

    download_dir = Path(erratum_config.download_dir)
    by_total = parse_download_dir_files(download_dir)
    existing_pages = by_total.get(last_total_items, set())
    to_download = sorted(set(range(1, last_total_items + 1)) - existing_pages)

    logger.info("  缺失页数: %d", len(to_download))
    if to_download:
        logger.info("  缺失页码: %s", to_download)

    missing_pages = []
    for page_num in to_download:
        if page_num + diff_items > 0:
            missing_pages.append(page_num + diff_items)
    logger.info("  需要下载的页码: %s", missing_pages)

    logger.info("-" * 60)

    # endregion

    # region 步骤5: 并发执行任务，按缺失页码下载到 download_dir

    logger.info("步骤5: 并发执行任务，按缺失页码下载到 download_dir")

    remove_console_handlers(logger)
    total_processed = 0
    total_success = 0
    total_error = 0

    if not to_download:
        logger.info("-" * 60)
    else:
        try:
            async with async_playwright() as playwright:
                res = await task(
                    missing_pages,
                    last_total_items,
                    erratum_config,
                    logger,
                    playwright,
                )
                total_processed = res.get("processed", 0)
                total_success = res.get("success", 0)
                total_error = res.get("error", 0)
            pass
        finally:
            restore_handlers_form_section(logger, config, section)

    logger.info("-" * 60)

    # endregion

    # region 步骤6: 结果汇总和统计

    logger.info("步骤6: 结果汇总和统计")

    logger.info("  处理总数: %d", total_processed)
    logger.info("  成功数: %d", total_success)
    logger.info("  失败数: %d", total_error)
    if total_processed > 0:
        logger.info("  成功率: %.2f%%", (total_success / total_processed) * 100)

    # endregion

    return {
        "ok": total_error == 0,
        "total": total_processed,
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
