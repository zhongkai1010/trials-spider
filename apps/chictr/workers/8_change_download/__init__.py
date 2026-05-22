"""ChiCTR 历史版本详情下载 worker 包."""

from .run import ChangeDownloadConfig, ChangeDownloadWorker

__all__ = ["ChangeDownloadWorker", "ChangeDownloadConfig"]
