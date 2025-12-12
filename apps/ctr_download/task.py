"""CHICTR 下载任务管理模块

提供浏览器生命周期管理、任务协调等功能。
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from playwright.sync_api import sync_playwright  # type: ignore

from common.browser import (  # type: ignore
    cleanup_browser_resources,
    create_browser_context_from_config,
)
from common.sqlite import DatabaseConfig, SQLiteClient  # type: ignore

from utils.database import (
    batch_update_ctr_trials_is_download,
    get_ctr_trials_undownloaded_data,
    update_ctr_trials_is_download,
)
from utils.page import download_and_save_page, open_pages
from utils.log import (
    format_batch_update_fallback,
    format_batch_update_success,
    format_database_close_error,
    format_thread_start,
    format_trial_complete,
    format_update_is_download_error,
)
from utils.constants import (
    RESULT_KEY_END_INDEX,
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_START_INDEX,
    RESULT_KEY_STATUS,
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_THREAD_ID,
    RESULT_KEY_TOTAL_PROCESSED,
    RESULT_STATUS_COMPLETED,
)


def process_trials_range(
    start_index: int,
    end_index: int,
    thread_id: int,
    database_path: str,
    base_url: str,
    download_path: Path,
    download_config: Dict,
    logger: logging.Logger,
    trials_pbar: Optional[Any] = None,
) -> Dict:
    """处理指定范围的试验数据

    每个线程创建一个浏览器实例，按分页处理数据。
    每批数据一次性打开所有标签页，逐个切换到标签下载后关闭。

    Args:
        start_index: 起始索引（从0开始）
        end_index: 结束索引（不包含）
        thread_id: 线程ID
        database_path: 数据库文件路径
        base_url: 基础URL
        download_path: 下载保存路径
        download_config: 下载配置字典
        logger: 日志对象
        trials_pbar: 进度条对象（可选），用于更新下载进度

    Returns:
        dict: 处理结果
    """
    # 步骤1: 记录线程开始处理的日志
    logger.info(format_thread_start(thread_id, start_index, end_index))

    # 步骤2: 转换为绝对路径（目录已在 run.py 中创建）
    download_path_abs = Path(download_path).resolve()

    # 步骤3: 在线程中创建独立的数据库连接（整个线程生命周期内复用）
    use_wal_mode = download_config.get("use_wal_mode", True)
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
    )
    thread_db = SQLiteClient(database_path, config)

    try:
        # 步骤4: 从数据库获取该索引范围内的未下载数据
        limit = end_index - start_index
        offset = start_index
        all_trials = get_ctr_trials_undownloaded_data(
            thread_db, limit=limit, offset=offset
        )
        total_count = len(all_trials)

        # 步骤5: 如果没有数据，直接返回空结果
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

        # 步骤6: 从配置中获取下载配置，设置分页大小（每批处理的记录数）
        page_size = download_config.get("page_size", 10)  # 分页大小（每批处理的记录数）
        # 步骤6.1: 获取是否启用批量操作的配置
        use_batch = download_config.get("db_batch_enabled", True)
        # 步骤6.2: 获取超时时间配置
        timeout_page_load_download = download_config.get(
            "timeout_page_load_download", 30000
        )

        # 步骤7: 初始化统计变量，用于记录处理过程中的成功数、失败数和处理总数
        total_processed = 0
        total_success = 0
        total_error = 0

        # 步骤8: 在线程中创建独立的 Playwright 实例和浏览器（整个线程生命周期内复用）
        with sync_playwright() as playwright:
            # 步骤9: 根据配置创建浏览器和上下文（包含 viewport、user_agent 等设置）
            browser, context = create_browser_context_from_config(
                playwright, download_config
            )

            try:
                # 步骤10: 按分页循环处理数据（每批处理 page_size 条记录）
                for page_start in range(0, total_count, page_size):
                    # 步骤11: 计算当前批次的结束位置（确保不超过总数据量）
                    page_end = min(page_start + page_size, total_count)
                    # 步骤12: 获取当前批次的数据切片
                    page_trials = all_trials[page_start:page_end]

                    # 步骤13: 处理一批数据（打开标签页、下载页面、保存文件、更新数据库）
                    page_load_strategy = download_config.get(
                        "page_load_strategy", "networkidle"
                    )

                    pages = open_pages(
                        context,
                        page_trials,
                        base_url,
                        logger,
                        timeout_page_load=timeout_page_load_download,
                        page_load_strategy=page_load_strategy,
                    )

                    success_count = 0
                    error_count = 0
                    success_reg_numbers: List[str] = []

                    for registration_number, trial_id, page in pages:
                        success = download_and_save_page(
                            page,
                            registration_number,
                            download_path_abs,
                            thread_db,
                            thread_id,
                            logger,
                            timeout_page_load=timeout_page_load_download,
                            page_load_strategy=page_load_strategy,
                        )
                        logger.info(
                            format_trial_complete(
                                thread_id, registration_number, success
                            )
                        )
                        if success:
                            success_count += 1
                            if use_batch:
                                success_reg_numbers.append(registration_number)
                            else:
                                try:
                                    update_ctr_trials_is_download(
                                        thread_db, registration_number, 1
                                    )
                                except (ValueError, OSError, RuntimeError) as e:
                                    logger.warning(
                                        format_update_is_download_error(
                                            thread_id, registration_number, e
                                        )
                                    )
                        else:
                            error_count += 1

                        if trials_pbar:
                            trials_pbar.update(1)
                            trials_pbar.set_postfix(
                                成功=success_count, 失败=error_count
                            )

                    if use_batch and success_reg_numbers:
                        try:
                            updated = batch_update_ctr_trials_is_download(
                                thread_db, success_reg_numbers, is_download=1
                            )
                            logger.info(format_batch_update_success(thread_id, updated))
                        except (ValueError, OSError, RuntimeError) as e:
                            logger.warning(format_batch_update_fallback(thread_id, e))
                            for reg_num in success_reg_numbers:
                                try:
                                    update_ctr_trials_is_download(thread_db, reg_num, 1)
                                except (ValueError, OSError, RuntimeError):
                                    pass

                    total_success += success_count
                    total_error += error_count
                    total_processed += success_count + error_count

                # 步骤15: 构建并返回处理结果字典（包含线程ID、索引范围、统计数据等）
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
                # 步骤16: 清理浏览器资源（关闭上下文和浏览器，释放系统资源）
                cleanup_browser_resources(browser, context, None, thread_id, logger)
    finally:
        try:
            thread_db.close()
        except (ValueError, OSError, RuntimeError) as e:
            logger.warning(format_database_close_error(thread_id, e))
