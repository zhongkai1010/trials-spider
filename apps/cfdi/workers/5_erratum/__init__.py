"""CFDI 勘误 worker 包

提供 run 供 main.py 调用；单独运行请执行 workers.erratum.main。
"""

from .run import run

__all__ = ["run"]
