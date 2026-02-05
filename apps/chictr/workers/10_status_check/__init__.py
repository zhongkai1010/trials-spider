"""ChiCTR 试验状态检查 worker 包. 提供 run 供 main 调用; 单独运行请执行 workers.status_check.main."""

from .run import run

__all__ = ["run"]
