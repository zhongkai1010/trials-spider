"""区域数据同步 worker；单独运行：``python -m workers.1_syn_region.main``。"""

from .run import run

__all__ = ["run"]
