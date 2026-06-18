"""研究者名称分类 worker 包."""

from .run import ClassifyConfig, ClassifyWorker  # pyright: ignore[reportMissingImports]

__all__ = ["ClassifyWorker", "ClassifyConfig"]
