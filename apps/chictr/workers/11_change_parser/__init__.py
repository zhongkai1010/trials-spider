"""ChiCTR 历史版本详情解析 worker 包."""

from .run import ChangeParserConfig, ChangeParserWorker  # pyright: ignore[reportMissingImports]

__all__ = ["ChangeParserWorker", "ChangeParserConfig"]
