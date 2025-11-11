"""CHICTR 下载工具函数模块

提供结果构建等工具函数。
"""

from typing import Dict

from spiders.ctr.download.core.constants import (
    RESULT_KEY_THREAD_ID,
    RESULT_KEY_START_INDEX,
    RESULT_KEY_END_INDEX,
    RESULT_KEY_TOTAL_PROCESSED,
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_STATUS,
    RESULT_STATUS_COMPLETED,
)


def build_result(
    thread_id: int,
    start_index: int,
    end_index: int,
    total_processed: int,
    success_count: int,
    error_count: int,
) -> Dict:
    """构建处理结果字典

    Args:
        thread_id: 线程ID
        start_index: 起始索引
        end_index: 结束索引
        total_processed: 总处理数
        success_count: 成功数
        error_count: 失败数

    Returns:
        dict: 处理结果
    """
    return {
        RESULT_KEY_THREAD_ID: thread_id,
        RESULT_KEY_START_INDEX: start_index,
        RESULT_KEY_END_INDEX: end_index,
        RESULT_KEY_TOTAL_PROCESSED: total_processed,
        RESULT_KEY_SUCCESS_COUNT: success_count,
        RESULT_KEY_ERROR_COUNT: error_count,
        RESULT_KEY_STATUS: RESULT_STATUS_COMPLETED,
    }

