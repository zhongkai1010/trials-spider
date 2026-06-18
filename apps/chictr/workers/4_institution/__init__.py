"""ChiCTR 机构信息解析 worker 包."""

from .run import InstitutionConfig, InstitutionWorker  # pyright: ignore[reportMissingImports]

__all__ = ["InstitutionWorker", "InstitutionConfig"]
