"""ChiCTR 详情页解析 worker 包."""

from .run import ParserConfig, ParserWorker  # pyright: ignore[reportMissingImports]

__all__ = ["ParserWorker", "ParserConfig"]
