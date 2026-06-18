"""中文相似度匹配 worker 包."""

from .run import CNSimilarityConfig, CnSimilarityWorker  # pyright: ignore[reportMissingImports]

__all__ = ["CnSimilarityWorker", "CNSimilarityConfig"]
