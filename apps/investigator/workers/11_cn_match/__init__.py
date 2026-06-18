"""中文研究者名称匹配 worker 包."""

from .run import CnMatchConfig, CnMatchWorker  # pyright: ignore[reportMissingImports]

__all__ = ["CnMatchWorker", "CnMatchConfig"]
