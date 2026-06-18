"""ChiCTR伦理委员会名称收集 worker 包."""

from .run import ChictrEthicConfig, ChictrEthicWorker  # pyright: ignore[reportMissingImports]

__all__ = ["ChictrEthicWorker", "ChictrEthicConfig"]
