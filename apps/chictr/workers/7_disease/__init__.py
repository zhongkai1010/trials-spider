"""ChiCTR 目标疾病信息解析 worker 包."""

from .run import DiseaseConfig, DiseaseWorker  # pyright: ignore[reportMissingImports]

__all__ = ["DiseaseWorker", "DiseaseConfig"]
