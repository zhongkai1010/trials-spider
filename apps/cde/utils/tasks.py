"""CDE 任务执行：页面范围 process_page_range、线程池与浏览器池 run_scraper_tasks。"""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from configparser import ConfigParser
from playwright.sync_api import sync_playwright
from tqdm import tqdm

from common.browser_pool import BrowserPool
from common.log import remove_console_handlers, restore_handlers_from_config

from .browser import create_context_and_goto
from .retry import scrape_single_page_with_retry
from .tqdm import update_progress
from .types import RetryPolicy


def process_page_range(
    start_page: int,
    end_page: int,
    url: str,
    browser_config: Dict[str, Any],
    save_dir: Path,
    logger: logging.Logger,
    browser_pool: BrowserPool,
    retry_policy: RetryPolicy,
    pbar: Optional[tqdm] = None,
    pbar_lock: Optional[threading.Lock] = None,
) -> Dict[str, int]:
    """处理指定页面范围：从浏览器池取浏览器，建独立 Context/Page，按页抓取，断路器与重试。"""
    result = {"processed": 0, "success": 0, "error": 0}
    thread_id = f"{start_page}-{end_page}"
    total_pages = end_page - start_page + 1
    threshold = retry_policy.circuit_breaker_threshold
    consecutive = 0

    thread_pbar: Optional[Any] = None
    if pbar is None:
        thread_pbar = tqdm(
            total=total_pages,
            desc=f"线程[{start_page}-{end_page}]",
            unit="页",
            position=None,
            leave=False,
        )

    browser = browser_pool.acquire(timeout=120.0)
    if browser is None:
        logger.error("线程 %s: 浏览器池 acquire 超时或池已关闭", thread_id)
        result["error"] = total_pages
        update_progress(thread_pbar, pbar, pbar_lock, total_pages)
        if thread_pbar:
            thread_pbar.close()
        return result

    try:
        context, page = create_context_and_goto(browser, browser_config, url)
    except Exception as e:
        logger.error(
            "线程 %s: create_context_and_goto 失败，错误 = %s",
            thread_id,
            e,
            exc_info=True,
        )
        browser_pool.release(browser)
        result["error"] = total_pages
        update_progress(thread_pbar, pbar, pbar_lock, total_pages)
        if thread_pbar:
            thread_pbar.close()
        return result

    try:
        for page_num in range(start_page, end_page + 1):
            if consecutive >= threshold:
                logger.warning(
                    "线程 %s: 断路器触发，连续失败 %d 次，暂停范围 [%d-%d]",
                    thread_id,
                    consecutive,
                    start_page,
                    end_page,
                )
                result["error"] += end_page - page_num + 1
                update_progress(thread_pbar, pbar, pbar_lock, end_page - page_num + 1)
                break
            try:
                ok, msg = scrape_single_page_with_retry(
                    page, page_num, save_dir, logger, retry_policy
                )
                result["processed"] += 1
                if ok:
                    consecutive = 0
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
                    consecutive += 1
                    result["error"] += 1
                    logger.error(
                        "线程 %s 范围 [%d-%d]: 第 %d 页失败，%s",
                        thread_id,
                        start_page,
                        end_page,
                        page_num,
                        msg,
                    )
            except Exception as e:
                consecutive += 1
                result["processed"] += 1
                result["error"] += 1
                logger.error(
                    "线程 %s 范围 [%d-%d]: 处理第 %d 页异常，错误 = %s",
                    thread_id,
                    start_page,
                    end_page,
                    page_num,
                    e,
                    exc_info=True,
                )
            update_progress(thread_pbar, pbar, pbar_lock, 1)

        logger.info(
            "线程 %s: 页面范围 [%d-%d] 处理完成，成功 = %d，失败 = %d",
            thread_id,
            start_page,
            end_page,
            result["success"],
            result["error"],
        )
    finally:
        try:
            context.close()
        except Exception:
            pass
        browser_pool.release(browser)

    if thread_pbar is not None:
        thread_pbar.close()

    return result


def run_scraper_tasks(
    task_ranges: List[Tuple[int, int]],
    url: str,
    browser_config: Dict[str, Any],
    save_dir_path: Path,
    logger: logging.Logger,
    thread_count: int,
    browser_pool_size: int,
    retry_policy: RetryPolicy,
    config: ConfigParser,
) -> Dict[str, int]:
    """创建浏览器池，提交线程池任务、汇总结果，控制台日志在 tqdm 期间移除。"""
    remove_console_handlers(logger)
    total_processed = 0
    total_success = 0
    total_error = 0

    try:
        with sync_playwright() as playwright:
            pool = BrowserPool(playwright, browser_config, browser_pool_size, logger)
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
                            pool,
                            retry_policy,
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
                pool.close()
    finally:
        restore_handlers_from_config(logger, config, clear_all=False)

    return {
        "total_processed": total_processed,
        "total_success": total_success,
        "total_error": total_error,
    }
