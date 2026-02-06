"""ChiCTR 研究者信息解析 worker 包. 提供 run 供 main 调用; 单独运行请执行 workers.investigator.main."""

from .run import run

__all__ = ["run"]
