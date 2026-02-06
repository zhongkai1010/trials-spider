"""ChiCTR 文件归档 worker 包. 提供 run 供 main 调用; 单独运行请执行 workers.archive.main."""

from .run import run

__all__ = ["run"]
