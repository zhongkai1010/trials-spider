"""CDE伦理委员会名称收集 worker 包."""

from .run import CdeEthicConfig, CdeEthicWorker  # pyright: ignore[reportMissingImports]

__all__ = ["CdeEthicWorker", "CdeEthicConfig"]
