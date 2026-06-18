"""CDE 研究者信息清理与映射 worker 包."""

from .run import CdeTrialConfig, CdeTrialWorker  # pyright: ignore[reportMissingImports]

__all__ = ["CdeTrialWorker", "CdeTrialConfig"]
