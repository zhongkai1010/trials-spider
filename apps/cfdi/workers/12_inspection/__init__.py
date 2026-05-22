"""CFDI 监督检查数据同步 worker 包."""

from .run import InspectionConfig, InspectionWorker

__all__ = ["InspectionWorker", "InspectionConfig"]
