"""行政区域数据归类单任务逻辑（占位）.

供 run.py 按需调用，当前为空实现。
"""

import logging
from typing import Any, Dict

from utils.types import ClassificationConfig


def task(
    config: ClassificationConfig,
    logger: logging.Logger,
    **kwargs: Any,
) -> Dict[str, int]:
    """单次归类任务（占位）。返回 inserted, skipped, error 统计."""
    # TODO: 实现具体归类逻辑
    return {"inserted": 0, "skipped": 0, "error": 0}
