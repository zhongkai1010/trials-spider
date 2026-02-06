"""CIDF数据机构名称清理与映射 worker 包. 提供 run 供 main 调用; 单独运行请执行 workers.3_cfdi.main."""

from .run import run

__all__ = ["run"]
