"""采集全国行政区划信息 worker 包."""

from .run import XzqhMcaConfig, XzqhMcaWorker  # pyright: ignore[reportMissingImports]

__all__ = ["XzqhMcaWorker", "XzqhMcaConfig"]
