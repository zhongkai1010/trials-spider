"""CTR 抓取任务: 按页范围多线程处理."""

import contextlib
import logging
from typing import Any, Dict, Optional, cast

from playwright.sync_api import sync_playwright

from common.browser import is_browser_connection_error
from common.browser_sync import create_browser_context_from_config, create_browser_page
from common.database import DatabaseConfig, SQLiteClient
from utils.browser import browser_resource_manager
from utils.constants import (
    RESULT_KEY_END_PAGE,
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_START_PAGE,
    RESULT_KEY_STATUS,
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_THREAD_ID,
    RESULT_KEY_TOTAL_PROCESSED,
    RESULT_STATUS_COMPLETED,
)
from utils.log import (
    format_browser_connection_error_exit,
    format_browser_resources_cleared,
    format_page_complete,
    format_page_error,
    format_page_range_complete,
    format_page_range_start,
    format_page_start,
    format_result_built,
)
from utils.page import process_single_page


def _build_result(
    thread_id: int,
    *,
    start_page: Optional[int] = None,
    end_page: Optional[int] = None,
    processed_count: int = 0,
    success_count: int = 0,
    error_count: int = 0,
) -> Dict:
    r = {
        RESULT_KEY_THREAD_ID: thread_id,
        RESULT_KEY_TOTAL_PROCESSED: processed_count,
        RESULT_KEY_SUCCESS_COUNT: success_count,
        RESULT_KEY_ERROR_COUNT: error_count,
        RESULT_KEY_STATUS: RESULT_STATUS_COMPLETED,
    }
    if start_page is not None and end_page is not None:
        r[RESULT_KEY_START_PAGE] = start_page
        r[RESULT_KEY_END_PAGE] = end_page
    return r


def process_pages_range(
    start_page: int,
    end_page: int,
    thread_id: int,
    database_config: DatabaseConfig,
    scraper_config: Dict[str, Any],
    pages_pbar: Optional[Any],
    logger: logging.Logger,
) -> Dict:
    """按页范围执行抓取任务.

    Args:
        start_page: 起始页(含).
        end_page: 结束页(含).
        thread_id: 线程编号.
        database_config: 数据库配置(由 run 通过 database_config_from_config 得到).
        scraper_config: 抓取配置(含 base_url, 超时等).
        pages_pbar: 进度条, 可选.
        logger: 日志对象.

    Returns:
        包含 thread_id, total_processed, success_count, error_count 等键的字典.
    """
    use_batch = scraper_config.get("db_batch_enabled", True)
    page_load_delay = scraper_config.get("sleep_page_load_delay", 1.0)
    base_url = scraper_config.get("base_url", "")

    logger.info("  %s", format_page_range_start(thread_id, start_page, end_page))

    with contextlib.closing(SQLiteClient(database_config.database_path, database_config)) as thread_db:
        processed_count = 0
        total_success = 0
        total_error = 0

        with sync_playwright() as playwright:
            browser, context = create_browser_context_from_config(playwright, cast(Dict[str, Any], scraper_config))
            page = None
            with browser_resource_manager(browser, context, page, thread_id, logger) as (
                _mb,
                managed_context,
                _mp,
            ):
                if managed_context is None:
                    raise RuntimeError("浏览器上下文创建失败")
                page = create_browser_page(managed_context)
                current_page = start_page

                while current_page <= end_page:
                    page_num = current_page
                    try:
                        logger.info("  %s", format_page_start(thread_id, start_page, end_page, page_num))
                        success_count, error_count = process_single_page(
                            page,
                            page_num,
                            base_url,
                            thread_db,
                            thread_id,
                            page_load_delay=page_load_delay,
                            use_batch=use_batch,
                            timeout_config=cast(Dict[str, Any], scraper_config),
                            pages_pbar=pages_pbar,
                        )
                        total_success += success_count
                        total_error += error_count
                        processed_count += 1
                        if pages_pbar:
                            pages_pbar.update(1)
                            pages_pbar.set_postfix(成功=total_success, 失败=total_error)
                        logger.info(
                            "  %s",
                            format_page_complete(thread_id, start_page, end_page, page_num, success_count, error_count),
                        )
                        current_page += 1

                    except (RuntimeError, ConnectionError, TimeoutError) as e:
                        total_error += 1
                        processed_count += 1
                        logger.error("  %s", format_page_error(thread_id, start_page, end_page, page_num, e))
                        if pages_pbar:
                            pages_pbar.update(1)
                            pages_pbar.set_postfix(成功=total_success, 失败=total_error)
                        if is_browser_connection_error(e):
                            logger.warning(
                                "  %s",
                                format_browser_connection_error_exit(thread_id, start_page, end_page, processed_count),
                            )
                            page = None
                            logger.info("  %s", format_browser_resources_cleared(thread_id))
                            logger.info("  %s", format_result_built(thread_id))
                            return _build_result(
                                thread_id,
                                start_page=start_page,
                                end_page=end_page,
                                processed_count=processed_count,
                                success_count=total_success,
                                error_count=total_error,
                            )
                        current_page += 1
                        continue

                    except Exception as e:
                        total_error += 1
                        processed_count += 1
                        logger.error(
                            "  %s", format_page_error(thread_id, start_page, end_page, page_num, e), exc_info=True
                        )
                        if pages_pbar:
                            pages_pbar.update(1)
                            pages_pbar.set_postfix(成功=total_success, 失败=total_error)
                        if is_browser_connection_error(e):
                            logger.warning(
                                "  %s",
                                format_browser_connection_error_exit(thread_id, start_page, end_page, processed_count),
                            )
                            page = None
                            logger.info("  %s", format_browser_resources_cleared(thread_id))
                            logger.info("  %s", format_result_built(thread_id))
                            return _build_result(
                                thread_id,
                                start_page=start_page,
                                end_page=end_page,
                                processed_count=processed_count,
                                success_count=total_success,
                                error_count=total_error,
                            )
                        current_page += 1
                        continue

                logger.info(
                    "  %s",
                    format_page_range_complete(
                        thread_id, start_page, end_page, processed_count, total_success, total_error
                    ),
                )
                return _build_result(
                    thread_id,
                    start_page=start_page,
                    end_page=end_page,
                    processed_count=processed_count,
                    success_count=total_success,
                    error_count=total_error,
                )
