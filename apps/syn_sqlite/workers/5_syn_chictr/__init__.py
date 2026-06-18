"""ChiCTR Worker 子包。"""

from .run import SynChictrConfig, SynChictrWorker  # pyright: ignore[reportMissingImports]

__all__ = ["SynChictrWorker", "SynChictrConfig"]
