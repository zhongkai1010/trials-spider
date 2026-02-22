"""NMPA 受理品种目录抓取 worker 包。提供 run 供 main 调用；单独运行请执行 python -m workers.accepted。"""

from .run import run

__all__ = ["run"]
