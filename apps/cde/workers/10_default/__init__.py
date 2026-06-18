"""临床试验默示许可 worker 包。"""

from .run import DefaultConfig, DefaultWorker  # pyright: ignore[reportMissingImports]

__all__ = ["DefaultWorker", "DefaultConfig"]
