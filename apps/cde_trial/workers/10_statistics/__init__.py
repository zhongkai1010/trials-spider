"""CDE 试验统计指标计算（statistics）worker 包

提供 run 供 main 或上层调用；单独运行请执行 workers.10_statistics.main。
"""

from .run import run

__all__ = ["run"]
