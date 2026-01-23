"""CDE 机构提取（institution）worker 包

提供 run 供 main 或上层调用；单独运行请执行 workers.institution.main。
"""

from .run import run

__all__ = ["run"]
