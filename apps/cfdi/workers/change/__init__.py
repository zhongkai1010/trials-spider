"""CFDI 机构变更比较 worker 包

提供 run 供 main.py 调用；单独运行请执行 workers.change.main。
"""

from .run import run

__all__ = ["run"]
