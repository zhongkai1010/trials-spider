"""CFDI 备案专业目录 worker 包."""

from .run import SpecialtyConfig, SpecialtyWorker  # pyright: ignore[reportMissingImports]

__all__ = ["SpecialtyWorker", "SpecialtyConfig"]
