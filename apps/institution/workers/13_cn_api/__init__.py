"""中文机构 API worker 包.

提供 run 供 main 调用; 单独运行请执行 workers.13_cn_api.main。
"""

from .run import run

__all__ = ["run"]

