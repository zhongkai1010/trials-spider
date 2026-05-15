"""CDE 试验药物提取（drug）worker 包

提供 run 供 main 或上层调用；单独运行请执行 workers.8_drug.main。
"""

from .run import run

__all__ = ["run"]
