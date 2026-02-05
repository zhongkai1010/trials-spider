"""ChiCTR 历史版本详情下载 worker 包. 提供 run 供 main 调用; 单独运行请执行 workers.change_download.main."""

from .run import run

__all__ = ["run"]
