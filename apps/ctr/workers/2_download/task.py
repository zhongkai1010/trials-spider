"""CTR 页面下载单任务: 浏览器生命周期, 拉取未下载数据, 打开页面, 下载保存, 批量更新 is_download."""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from playwright.sync_api import sync_playwright

from common.browser import cleanup_browser_resources
from common.browser_sync import create_browser_context_from_config
from common.database import DatabaseConfig, SQLiteClient
from database.trials import (
    batch_update_ctr_trials_is_download,
    get_ctr_trials_undownloaded_data,
    update_ctr_trials_is_download,
)

from ._constants import (
    RESULT_KEY_END_INDEX,
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_START_INDEX,
    RESULT_KEY_STATUS,
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_THREAD_ID,
    RESULT_KEY_TOTAL_PROCESSED,
    RESULT_STATUS_COMPLETED,
)
from ._log_fmt import (
    format_batch_update_fallback,
    format_batch_update_success,
    format_database_close_error,
    format_thread_start,
    format_trial_complete,
    format_update_is_download_error,
)
from ._page import download_and_save_page, open_pages


def task(
    start_index: int,
    end_index: int,
    thread_id: int,
    database_config: DatabaseConfig,
    base_url: str,
    download_path: Path,
    download_config: Dict[str, Any],
    logger: logging.Logger,
    trials_pbar: Optional[Any] = None,
) -> Dict[str, Any]:
    """处理 [start_index, end_index) 范围内未下载试验: 拉取数据, 按批打开页面, 下载保存, 更新 is_download.

    Args:
        start_index: 起始索引(含).
        end_index: 结束索引(不含).
        thread_id: 线程编号.
        database_config: 数据库配置(由 run 通过 database_config_from_config 得到).
        base_url: 基础 URL.
        download_path: 下载保存目录.
        download_config: 下载配置(含 page_size, 超时等).
        logger: 日志对象.
        trials_pbar: 进度条, 可选.

    Returns:
        包含 thread_id, total_processed, success_count, error_count 等键的字典.
    """
    logger.info(format_thread_start(thread_id, start_index, end_index))
    download_path_abs = Path(download_path).resolve()
    thread_db = SQLiteClient(database_config.database_path, database_config)

    try:
        limit = end_index - start_index
        offset = start_index
        all_trials = get_ctr_trials_undownloaded_data(thread_db, limit=limit, offset=offset)
        total_count = len(all_trials)

        if total_count == 0:
            return {
                RESULT_KEY_THREAD_ID: thread_id,
                RESULT_KEY_START_INDEX: start_index,
                RESULT_KEY_END_INDEX: end_index,
                RESULT_KEY_TOTAL_PROCESSED: 0,
                RESULT_KEY_SUCCESS_COUNT: 0,
                RESULT_KEY_ERROR_COUNT: 0,
                RESULT_KEY_STATUS: RESULT_STATUS_COMPLETED,
            }

        page_size = download_config.get("page_size", 10)
        use_batch = download_config.get("db_batch_enabled", True)
        timeout_dl = download_config.get("timeout_page_load_download", 30000)
        total_processed = 0
        total_success = 0
        total_error = 0

        with sync_playwright() as playwright:
            browser, context = create_browser_context_from_config(playwright, download_config)
            try:
                page_load_strategy = download_config.get("page_load_strategy", "networkidle")
                for page_start in range(0, total_count, page_size):
                    page_end = min(page_start + page_size, total_count)
                    page_trials = all_trials[page_start:page_end]
                    pages = open_pages(
                        context,
                        page_trials,
                        base_url,
                        logger,
                        timeout_page_load=timeout_dl,
                        page_load_strategy=page_load_strategy,
                    )
                    success_count = 0
                    error_count = 0
                    success_reg_numbers: List[str] = []

                    for registration_number, _trial_id, page in pages:
                        ok = download_and_save_page(
                            page,
                            registration_number,
                            download_path_abs,
                            thread_db,
                            thread_id,
                            logger,
                            timeout_page_load=timeout_dl,
                            page_load_strategy=page_load_strategy,
                        )
                        logger.info(format_trial_complete(thread_id, registration_number, ok))
                        if ok:
                            success_count += 1
                            if use_batch:
                                success_reg_numbers.append(registration_number)
                            else:
                                try:
                                    update_ctr_trials_is_download(thread_db, registration_number, 1)
                                except (ValueError, OSError, RuntimeError) as e:
                                    logger.warning(format_update_is_download_error(thread_id, registration_number, e))
                        else:
                            error_count += 1
                        if trials_pbar:
                            trials_pbar.update(1)
                            trials_pbar.set_postfix(成功=success_count, 失败=error_count)

                    if use_batch and success_reg_numbers:
                        try:
                            updated = batch_update_ctr_trials_is_download(thread_db, success_reg_numbers, is_download=1)
                            logger.info(format_batch_update_success(thread_id, updated))
                        except (ValueError, OSError, RuntimeError) as e:
                            logger.warning(format_batch_update_fallback(thread_id, e))
                            for rn in success_reg_numbers:
                                try:
                                    update_ctr_trials_is_download(thread_db, rn, 1)
                                except (ValueError, OSError, RuntimeError):
                                    pass

                    total_success += success_count
                    total_error += error_count
                    total_processed += success_count + error_count

                return {
                    RESULT_KEY_THREAD_ID: thread_id,
                    RESULT_KEY_START_INDEX: start_index,
                    RESULT_KEY_END_INDEX: end_index,
                    RESULT_KEY_TOTAL_PROCESSED: total_processed,
                    RESULT_KEY_SUCCESS_COUNT: total_success,
                    RESULT_KEY_ERROR_COUNT: total_error,
                    RESULT_KEY_STATUS: RESULT_STATUS_COMPLETED,
                }
            finally:
                cleanup_browser_resources(browser, context, None, thread_id, logger)
    finally:
        try:
            thread_db.close()
        except (ValueError, OSError, RuntimeError) as e:
            logger.warning(format_database_close_error(thread_id, e))
