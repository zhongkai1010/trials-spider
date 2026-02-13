"""采集区划信息单任务逻辑（占位）.

供 run.py 按需调用，当前为空实现。
"""

import logging
from typing import Any, Dict

from utils.types import QuhuaConfig


def task(
    config: QuhuaConfig,
    logger: logging.Logger,
    **kwargs: Any,
) -> Dict[str, int]:
    """单次采集任务（占位）。返回 inserted, skipped, error 统计."""
    # TODO: 实现具体采集逻辑
    return {"inserted": 0, "skipped": 0, "error": 0}
