"""研究者数据同步 worker 包。"""

from .run import SynInvestigatorConfig, SynInvestigatorWorker  # pyright: ignore[reportMissingImports]

__all__ = ["SynInvestigatorConfig", "SynInvestigatorWorker"]
