"""NMPA 受理品种目录抓取单任务。

线程内根据 start_index、end_index 处理指定范围内的数据。
"""

import logging
from typing import Any, Dict

from utils.types import AcceptedConfig


def task(
    start_index: int,
    end_index: int,
    thread_id: int,
    accepted_config: AcceptedConfig,
    config: Any,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理指定范围 [start_index, end_index) 的受理品种数据。

    TODO: 实现抓取与写入逻辑（打开 target_url，按分页或范围抓取，写入 nmpa_accepted 表）。

    Args:
        start_index: 起始索引（含）
        end_index: 结束索引（不含）
        thread_id: 线程编号
        accepted_config: 受理品种配置
        config: ConfigParser
        logger: 日志

    Returns:
        {"inserted": N, "skipped": N, "error": N}
    """
    # TODO: 实现任务逻辑
    _ = (start_index, end_index, thread_id, accepted_config, config)
    logger.debug("  线程 %d 待处理范围 [%d, %d)", thread_id, start_index, end_index)
    return {"inserted": 0, "skipped": 0, "error": 0}
