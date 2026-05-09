"""NMPA 临床试验默示许可单任务。TODO: 实现。"""
import logging
from typing import Any, Dict

from utils.types import ImplicitConfig


def task(
    start_index: int,
    end_index: int,
    thread_id: int,
    worker_config: ImplicitConfig,
    config: Any,
    logger: logging.Logger,
) -> Dict[str, int]:
    """TODO: 实现任务逻辑。"""
    _ = (start_index, end_index, thread_id, worker_config, config)
    logger.debug("  线程 %d 待处理 [%d, %d)", thread_id, start_index, end_index)
    return {"inserted": 0, "skipped": 0, "error": 0}
