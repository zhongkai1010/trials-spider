"""CTR 研究者信息清理与映射 worker 包."""

from .run import CtrConfig, CtrWorker  # pyright: ignore[reportMissingImports]

__all__ = ["CtrWorker", "CtrConfig"]
