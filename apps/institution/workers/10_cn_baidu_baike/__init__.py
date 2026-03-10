"""百度百科机构名称解析 worker 包.

提供 run 供 main 调用; 单独运行请执行 workers.10_cn_baidu_baike.main。
"""

from .run import run

__all__ = ["run"]
