"""CDE 勘误 / 错误处理 worker 包。

目前仅提供基础结构，占位以便后续实现具体逻辑。

main.py 和 apps/cde/main.py 都通过 `from workers.erratum import run`
来调用本 worker，因此这里需要导出 run 符号。
"""

from .run import run

__all__ = ["run"]
