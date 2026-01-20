"""CDE 数据抓取 worker 模块

合并了 main.py、run.py、task.py 的功能，提供统一的 worker_scraper 函数。
模块内按职责拆分为：配置加载、浏览器启动、单页抓取、进度更新、任务范围执行。
"""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common.log import remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from configparser import ConfigParser
from playwright.sync_api import sync_playwright
from tqdm import tqdm

from utils.types import ScraperConfig
from utils.browser import get_total_pages, jump_to_page, open_browser_and_goto
from utils.file import get_filename, save_page
from utils.tqdm import update_progress
from utils.config import extract_browser_config


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------


def _load_scraper_config(config: ConfigParser) -> ScraperConfig:
    """从 ConfigParser 加载并合并抓取配置（浏览器、页面、线程、文件）。"""
    browser_config = extract_browser_config(config)
    url = config.get(
        "browser",
        "target_url",
        fallback="http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml",
    )
    thread_count = config.getint("thread", "thread_count", fallback=10)
    save_dir = config.get(
        "file", "save_dir", fallback="D:/projects/spider-trials/data/cde"
    )
    return ScraperConfig(
        browser_config=browser_config,
        url=url,
        thread_count=thread_count,
        save_dir=save_dir,
    )


# ---------------------------------------------------------------------------
# 单页抓取
# ---------------------------------------------------------------------------


def _scrape_single_page(
    page: Any,
    page_num: int,
    save_dir: Path,
    logger: logging.Logger,
) -> Tuple[bool, str]:
    """对当前页面执行：跳转到 page_num -> 取文件名 -> 保存。下一页由循环下次调用 gotopage(N+1)。

    Returns:
        (True, filepath) 成功；(False, "no_filename") 获取文件名失败。
    """
    jump_to_page(page, page_num, logger)
    filename = get_filename(page)
    if not filename:
        return (False, "no_filename")
    filepath = save_page(page, filename, save_dir)
    return (True, filepath)


# ---------------------------------------------------------------------------
# 页面范围任务（单线程执行）
# ---------------------------------------------------------------------------


def process_page_range(
    start_page: int,
    end_page: int,
    url: str,
    browser_config: Dict[str, Any],
    save_dir: Path,
    logger: logging.Logger,
    pbar: Optional[tqdm] = None,
    pbar_lock: Optional[threading.Lock] = None,
) -> Dict[str, int]:
    """处理指定页面范围的任务：启动浏览器、按页抓取、汇总统计。"""
    result = {"processed": 0, "success": 0, "error": 0}
    thread_id = f"{start_page}-{end_page}"
    total_pages = end_page - start_page + 1

    thread_pbar: Optional[Any] = None
    if pbar is None:
        thread_pbar = tqdm(
            total=total_pages,
            desc=f"线程[{start_page}-{end_page}]",
            unit="页",
            position=None,
            leave=False,
        )

    try:
        with sync_playwright() as playwright:
            browser, _context, page = open_browser_and_goto(
                playwright, browser_config, url
            )
            try:
                for page_num in range(start_page, end_page + 1):
                    try:
                        ok, msg = _scrape_single_page(page, page_num, save_dir, logger)
                        result["processed"] += 1
                        if ok:
                            result["success"] += 1
                            logger.info(
                                "线程 %s 范围 [%d-%d]: 第 %d 页已保存到 %s",
                                thread_id,
                                start_page,
                                end_page,
                                page_num,
                                msg,
                            )
                        else:
                            result["error"] += 1
                            logger.error(
                                "线程 %s 范围 [%d-%d]: 第 %d 页获取文件名失败，跳过保存",
                                thread_id,
                                start_page,
                                end_page,
                                page_num,
                            )
                    except Exception as e:
                        result["processed"] += 1
                        result["error"] += 1
                        logger.error(
                            "线程 %s 范围 [%d-%d]: 处理第 %d 页失败，错误 = %s",
                            thread_id,
                            start_page,
                            end_page,
                            page_num,
                            e,
                            exc_info=True,
                        )
                    update_progress(thread_pbar, pbar, pbar_lock, 1)
            finally:
                browser.close()

        logger.info(
            "线程 %s: 页面范围 [%d-%d] 处理完成，成功 = %d，失败 = %d",
            thread_id,
            start_page,
            end_page,
            result["success"],
            result["error"],
        )

    except Exception as e:
        logger.error(
            "线程 %s: 处理页面范围 [%d-%d] 失败，错误 = %s",
            thread_id,
            start_page,
            end_page,
            e,
            exc_info=True,
        )
        result["error"] += end_page - start_page + 1
        update_progress(thread_pbar, pbar, pbar_lock, total_pages - result["processed"])
    finally:
        if thread_pbar is not None:
            thread_pbar.close()

    return result


# ---------------------------------------------------------------------------
# 线程池执行与结果汇总
# ---------------------------------------------------------------------------


def _run_scraper_tasks(
    task_ranges: List[Tuple[int, int]],
    url: str,
    browser_config: Dict[str, Any],
    save_dir_path: Path,
    logger: logging.Logger,
    thread_count: int,
    config: ConfigParser,
) -> Dict[str, int]:
    """提交线程池任务、汇总结果，并在执行前后管理控制台日志（避免干扰 tqdm）。"""
    remove_console_handlers(logger)
    total_processed = 0
    total_success = 0
    total_error = 0

    try:
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            futures = {}
            for start_page, end_page in task_ranges:
                future = executor.submit(
                    process_page_range,
                    start_page,
                    end_page,
                    url,
                    browser_config,
                    save_dir_path,
                    logger,
                )
                futures[future] = (start_page, end_page)

            for future in as_completed(futures):
                start_page, end_page = futures[future]
                try:
                    res = future.result()
                    total_processed += res["processed"]
                    total_success += res["success"]
                    total_error += res["error"]
                except Exception as e:
                    total_error += end_page - start_page + 1
                    logger.error(
                        "步骤4: 任务 [%d-%d] 执行失败，错误 = %s",
                        start_page,
                        end_page,
                        e,
                        exc_info=True,
                    )
    finally:
        restore_handlers_from_config(logger, config, clear_all=False)

    return {
        "total_processed": total_processed,
        "total_success": total_success,
        "total_error": total_error,
    }


# ---------------------------------------------------------------------------
# 对外 Worker 入口
# ---------------------------------------------------------------------------


def worker_scraper(
    logger: logging.Logger,
    config: ConfigParser,
) -> Dict[str, Any]:
    """CDE 数据抓取 worker：加载配置 -> 获取总页数 -> 拆分任务 -> 线程池执行 -> 返回统计。"""
    cfg = _load_scraper_config(config)

    logger.info("步骤1: 配置加载")
    logger.info(
        "  浏览器配置: headless=%s, viewport=%dx%d, timeout=%dms",
        cfg.browser_config.get("headless"),
        cfg.browser_config.get("viewport_width"),
        cfg.browser_config.get("viewport_height"),
        cfg.browser_config.get("page_timeout"),
    )
    logger.info("  目标URL: %s", cfg.url)
    logger.info("  线程数: %d", cfg.thread_count)
    logger.info("  保存目录: %s", cfg.save_dir)

    total_pages = get_total_pages(cfg.url, cfg.browser_config, logger)
    if total_pages <= 0:
        logger.error("步骤2失败: 无法获取总页数，任务终止")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("步骤2: 获取总页数，总页数 = %d", total_pages)

    task_ranges = split_tasks(total_pages, cfg.thread_count, start_index=1)
    logger.info(
        "步骤3: 任务范围计算，线程数 = %d，总页数 = %d，共 %d 个任务",
        cfg.thread_count,
        total_pages,
        len(task_ranges),
    )

    save_dir_path = Path(cfg.save_dir)
    stats = _run_scraper_tasks(
        task_ranges,
        cfg.url,
        cfg.browser_config,
        save_dir_path,
        logger,
        cfg.thread_count,
        config,
    )

    logger.info(
        "步骤4: 线程池任务执行，总处理 = %d，成功 = %d，失败 = %d",
        stats["total_processed"],
        stats["total_success"],
        stats["total_error"],
    )

    return {
        "ok": True,
        "total": total_pages,
        "inserted": stats["total_success"],
        "skipped": 0,
        "error": stats["total_error"],
    }
