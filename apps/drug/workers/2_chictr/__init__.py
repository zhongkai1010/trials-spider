"""ChiCTR药品名称收集 worker 包."""

from .run import ChictrDrugConfig, ChictrDrugWorker

__all__ = ["ChictrDrugWorker", "ChictrDrugConfig"]
