"""CFDI 注销记录检测 worker 包。"""

from .run import UnregisterConfig, UnregisterWorker  # pyright: ignore[reportMissingImports]

__all__ = ["UnregisterWorker", "UnregisterConfig"]
