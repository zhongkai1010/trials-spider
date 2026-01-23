"""CFDI 注销记录检测 worker 包

提供 run 供 main.py 调用；单独运行请执行 workers.unregister.main。
"""

from .run import run

__all__ = ["run"]
