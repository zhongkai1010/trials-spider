"""CDE 勘误 / 错误处理 run 模块

提供 run 入口及主流程逻辑：
1. 读取 load_cde_config 下与 download_dir 相关的状态文件，仅当 last_updated_count == 0 时执行
2. 获取总记录数（get_trial_total_items）
3. 扫描 download_dir 下带「总条数-页码-注册号」的文件名，计算缺失顺序并换算为当前总记录数下的新页码列表
4. 使用 fetch_single_page_once 按新页码循环下载到 download_dir
5. 结果汇总和统计
"""

import logging
import re
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import aiofiles
from playwright.async_api import async_playwright

from apps.cde.constants import LAST_UPDATED_COUNT_KEY
from common.browser import load_browser_config
from common.browser_asyn import create_browser, create_context_and_goto
from common.file import read_status_value
from common.log import (
    load_log_config,
    remove_console_handlers,
    restore_handlers_from_config,
)
from common.worker import worker_run_async
from utils.browser import fetch_single_page_once, get_trial_total_items
from utils.config import load_cde_config, load_erratum_config

# 带「总条数-页码-注册号」的文件名：{total}-{page}-{registration_number}.html
FILENAME_PATTERN = re.compile(r"^(\d+)-(\d+)-(.+)\.html$")


def _parse_download_dir_files(download_dir: Path) -> Dict[int, Set[int]]:
    """解析 download_dir 下所有匹配「总条数-页码-注册号.html」的文件，按总条数分组得到已有页码集合。

    Returns:
        { total_in_file: set(page_num, ...), ... }
    """
    by_total: Dict[int, Set[int]] = {}
    if not download_dir.exists() or not download_dir.is_dir():
        return by_total
    for path in download_dir.glob("*.html"):
        if not path.is_file():
            continue
        m = FILENAME_PATTERN.match(path.name)
        if not m:
            continue
        total_in_file = int(m.group(1))
        page_num = int(m.group(2))
        if total_in_file not in by_total:
            by_total[total_in_file] = set()
        by_total[total_in_file].add(page_num)
    return by_total


def _compute_missing_then_new_pages(
    by_total: Dict[int, Set[int]],
    current_total_items: int,
) -> List[int]:
    """根据已有文件按总条数分组的页码，计算缺失的页码，再按规则换算为当前总记录数下的新页码。

    规则：差值 = current_total_items - 文件名中的总条数；新页码 = 文件名中的页码 + 差值。
    """
    new_pages: List[int] = []
    for total_in_file, pages in by_total.items():
        if total_in_file <= 0:
            continue
        missing = set(range(1, total_in_file + 1)) - pages
        diff = current_total_items - total_in_file
        for page in missing:
            new_page = page + diff
            if 1 <= new_page <= current_total_items:
                new_pages.append(new_page)
    new_pages.sort()
    # 去重（同一新页码可能由不同 total 推导出）
    seen: Set[int] = set()
    unique: List[int] = []
    for p in new_pages:
        if p not in seen:
            seen.add(p)
            unique.append(p)
    return unique


async def _run_async(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """CDE 勘误异步主流程。"""
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 初始化配置")
    try:
        cde_config = load_cde_config(config, logger)
        browser_config = load_browser_config(config)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    status_file = Path(cde_config.status_file)
    last_updated_count = read_status_value(
        status_file,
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

    logger.info("-" * 60)

    # 步骤2: 获取总记录数
    logger.info("步骤2: 获取总记录数")
    total_items = await get_trial_total_items(
        cde_config.target_url,
        browser_config,
        logger,
    )
    if total_items <= 0:
        logger.error("  获取总记录数失败，任务终止")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("  总记录数: %d", total_items)
    logger.info("-" * 60)

    # 步骤3: 扫描 download_dir，计算缺失顺序并换算新页码列表
    logger.info("步骤3: 扫描下载目录并计算待补全页码")
    download_dir = Path(cde_config.download_dir)
    by_total = _parse_download_dir_files(download_dir)
    if not by_total:
        logger.info("  未发现带「总条数-页码-注册号」的 HTML 文件，无需勘误")
        logger.info("-" * 60)
        return {
            "ok": True,
            "total": 0,
            "inserted": 0,
            "skipped": 0,
            "error": 0,
        }

    to_download = _compute_missing_then_new_pages(by_total, total_items)
    if not to_download:
        logger.info("  无缺失顺序，无需下载")
        logger.info("-" * 60)
        return {
            "ok": True,
            "total": 0,
            "inserted": 0,
            "skipped": 0,
            "error": 0,
        }

    logger.info("  待补全的新页码列表（共 %d 项）: %s", len(to_download), to_download)
    logger.info("-" * 60)

    # 步骤4: 按新页码循环下载到 download_dir
    logger.info("步骤4: 按新页码下载到下载目录")
    remove_console_handlers(logger)
    total_processed = 0
    total_success = 0
    total_error = 0

    try:
        async with async_playwright() as playwright:
            browser = await create_browser(playwright, browser_config)
            try:
                context, page, response = await create_context_and_goto(
                    browser,
                    browser_config,
                    cde_config.target_url,
                )
            except Exception as e:
                logger.error("  创建上下文并打开页面失败: %s", e, exc_info=True)
                await browser.close()
                return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": len(to_download)}

            download_dir.mkdir(parents=True, exist_ok=True)
            range_id = "erratum"

            for page_num in to_download:
                ok, filename, html_or_message = await fetch_single_page_once(
                    page,
                    page_num=page_num,
                    logger=logger,
                    range_id=range_id,
                    total_items=total_items,
                )
                total_processed += 1
                if ok:
                    total_success += 1
                    out_path = download_dir / filename
                    try:
                        async with aiofiles.open(out_path, "w", encoding="utf-8") as f:
                            await f.write(html_or_message)
                    except Exception as e:  # noqa: BLE001
                        logger.error("  写入文件失败: %s，错误: %s", out_path, e)
                        total_error += 1
                else:
                    total_error += 1
                    logger.error("  第 %d 页下载失败: %s", page_num, html_or_message)

            try:
                await context.close()
            except Exception:
                pass
            try:
                await browser.close()
            except Exception:
                pass
    finally:
        log_config = load_log_config(config, section)
        log_config.clear_all = False
        try:
            erratum_config = load_erratum_config(config, None)
            if erratum_config.log_filename:
                log_config.log_filename = erratum_config.log_filename
        except Exception:
            pass
        restore_handlers_from_config(logger, log_config)

    logger.info("-" * 60)
    logger.info("步骤5: 结果汇总和统计")
    logger.info("  处理总数: %d", total_processed)
    logger.info("  成功数: %d", total_success)
    logger.info("  失败数: %d", total_error)
    if total_processed > 0:
        logger.info("  成功率: %.2f%%", (total_success / total_processed) * 100)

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
