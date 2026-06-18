"""ChiCTR 详情页下载 worker 包."""

from .run import DownloadConfig, DownloadWorker  # pyright: ignore[reportMissingImports]

__all__ = ["DownloadWorker", "DownloadConfig"]
