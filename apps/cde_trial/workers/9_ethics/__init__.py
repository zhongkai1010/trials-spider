"""CDE 伦理委员会信息提取（ethics）worker 包

提供 run 供 main 或上层调用；单独运行请执行 workers.9_ethics.main。
"""

from .run import run

__all__ = ["run"]
