"""ChiCTR 数据同步 worker 包。"""

from .run import SynChictrConfig, SynChictrWorker  # pyright: ignore[reportMissingImports]

__all__ = ["SynChictrConfig", "SynChictrWorker"]
