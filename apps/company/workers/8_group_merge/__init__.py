"""分组聚合公司标准表 worker 包."""

from .run import GroupMergeConfig, GroupMergeWorker  # pyright: ignore[reportMissingImports]

__all__ = ["GroupMergeWorker", "GroupMergeConfig"]
