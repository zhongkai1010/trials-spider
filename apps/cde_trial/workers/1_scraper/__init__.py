"""scraper worker package."""

from .run import ScraperConfig, ScraperWorker  # pyright: ignore[reportMissingImports]

__all__ = ["ScraperWorker", "ScraperConfig"]
