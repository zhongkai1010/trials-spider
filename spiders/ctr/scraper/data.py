"""CHICTR 数据抓取数据处理模块

提供数据保存相关的功能，包括批量操作和逐条处理。
"""

import os
import sys
from typing import List, Optional, Any

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.sqlite import SQLiteClient

from store import (
    insert_ctr_trials_if_not_exists,
    update_ctr_trials_is_download,
    batch_insert_or_update_ctr_trials,
)
from spiders.ctr.scraper.log import (
    format_data_insert_success,
    format_data_exists,
    format_data_insert_error,
    format_batch_insert_success,
    format_batch_update_success,
    format_batch_operation_fallback,
)
from spiders.ctr.scraper.constants import (
    FIELD_REGISTRATION_NUMBER,
    DEFAULT_EMPTY_STRING,
)

logger = logging.getLogger(__name__)


def save_page_data(
    row_data_list: List[dict],
    thread_db: SQLiteClient,
    thread_id: int,
    use_batch: bool = True,
    pages_pbar: Optional[Any] = None,
) -> tuple[int, int]:
    """保存页面数据到数据库（支持批量操作优化）

    Args:
        row_data_list: 行数据列表
        thread_db: 数据库连接
        thread_id: 线程ID
        use_batch: 是否使用批量操作（默认 True）
        pages_pbar: 页面进度条对象（可选），用于更新数据条数进度

    Returns:
        tuple: (成功数量, 失败数量)
    """
    if not row_data_list:
        return 0, 0

    # 优先使用批量操作（优化点 #3, #26）
    if use_batch:
        try:
            insert_count, update_count = batch_insert_or_update_ctr_trials(
                thread_db, row_data_list
            )

            success_count = insert_count + update_count

            # 批量操作完成后，一次性更新进度条（批量操作无法逐条更新）
            if pages_pbar:
                pages_pbar.update(success_count)

            # 记录批量操作日志（优化点 #10 - 日志格式统一）
            if insert_count > 0:
                logger.info(format_batch_insert_success(thread_id, insert_count))
            if update_count > 0:
                logger.info(format_batch_update_success(thread_id, update_count))

            return success_count, 0

        except Exception as e:
            # 批量操作失败，回退到逐条处理（兼容性）
            # 优化点 #10 - 日志格式统一：使用格式化函数
            logger.warning(format_batch_operation_fallback(thread_id, e))
            return save_page_data_fallback(row_data_list, thread_db, thread_id, pages_pbar)

    # 不使用批量操作，直接使用逐条处理
    return save_page_data_fallback(row_data_list, thread_db, thread_id, pages_pbar)


def save_page_data_fallback(
    row_data_list: List[dict],
    thread_db: SQLiteClient,
    thread_id: int,
    pages_pbar: Optional[Any] = None,
) -> tuple[int, int]:
    """保存页面数据到数据库（逐条处理，作为批量操作的降级方案）

    Args:
        row_data_list: 行数据列表
        thread_db: 数据库连接
        thread_id: 线程ID
        pages_pbar: 页面进度条对象（可选），用于更新数据条数进度

    Returns:
        tuple: (成功数量, 失败数量)
    """
    success_count = 0
    error_count = 0

    for row_data in row_data_list:
        registration_number = row_data.get(
            FIELD_REGISTRATION_NUMBER, DEFAULT_EMPTY_STRING
        )

        try:
            inserted = insert_ctr_trials_if_not_exists(thread_db, row_data)
            if inserted:
                success_count += 1
                logger.info(format_data_insert_success(thread_id, registration_number))
            else:
                # 数据已存在，更新 is_download = 0（表示需要重新下载）
                update_ctr_trials_is_download(
                    thread_db, registration_number, is_download=0
                )
                logger.info(format_data_exists(thread_id, registration_number))
                success_count += 1
            
            # 每保存一条数据就更新进度条
            if pages_pbar:
                pages_pbar.update(1)
        except Exception as e:
            error_count += 1
            logger.error(format_data_insert_error(thread_id, registration_number, e))

    return success_count, error_count
