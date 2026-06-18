"""ChiCTR 列表抓取 worker 包."""

from .run import ScraperConfig, ScraperWorker  # pyright: ignore[reportMissingImports]

__all__ = ["ScraperWorker", "ScraperConfig"]
