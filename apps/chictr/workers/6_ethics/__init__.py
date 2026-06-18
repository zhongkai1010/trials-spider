"""ChiCTR 伦理委员会信息解析 worker 包."""

from .run import EthicsConfig, EthicsWorker  # pyright: ignore[reportMissingImports]

__all__ = ["EthicsWorker", "EthicsConfig"]
