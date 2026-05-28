"""纯中文药品名称清洗 worker 包."""

from .run import CnPureCleansingConfig, CnPureCleansingWorker

__all__ = ["CnPureCleansingWorker", "CnPureCleansingConfig"]
