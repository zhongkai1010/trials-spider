"""ChiCTR 研究者信息解析 worker 包."""

from .run import InvestigatorConfig, InvestigatorWorker  # pyright: ignore[reportMissingImports]

__all__ = ["InvestigatorWorker", "InvestigatorConfig"]
