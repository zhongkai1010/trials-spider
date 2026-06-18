"""机构数据同步 worker 包。"""

from .run import SynInstitutionConfig, SynInstitutionWorker  # pyright: ignore[reportMissingImports]

__all__ = ["SynInstitutionConfig", "SynInstitutionWorker"]
