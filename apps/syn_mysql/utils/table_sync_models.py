"""syn_mysql 表同步策略模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Literal, Self

from common.log import Logger
from common.mysql import UID_COLUMN

SYNC_CHUNK_SIZE = 1000
SYNC_UPDATE_EXCLUDE_COLUMNS: frozenset[str] = frozenset({"id", UID_COLUMN, "created_at"})
SyncMode = Literal["insert_missing", "upsert"]
SyncTableExecutor = Literal["generic", "custom"]
SyncTableHandler = Callable[[Any, str | Path, Logger], dict[str, int]]


@dataclass(frozen=True)
class TableSyncSpec:
    """单张表的同步策略声明。

    示例：
    - ``TableSyncSpec("cfdi_investigator", "cfdi_investigator")``：
      默认按 ``uid`` 判断目标表是否已存在，存在则跳过，不存在则插入。
    - ``TableSyncSpec("cfdi_institution", "cfdi_institution", mode="upsert",
      match_columns=("registration_number",), update_columns=("institution_name",))``：
      按备案号判断是否存在，存在则只更新指定字段，不存在则插入整行。
    - ``TableSyncSpec("trial_site", "trial_site", match_columns=("trial_id", "site_id"))``：
      按多个字段组合判断目标表是否已存在。
    - ``TableSyncSpec("stat_table", "stat_table", clear_before_sync=True)``：
      同步前先清空目标表全部数据，再按策略写入源表数据。
    """

    source_table: str = field(metadata={"comment": "源 SQLite 表名，例如 cfdi_institution。"})
    target_table: str = field(metadata={"comment": "目标 MySQL 表名，例如 cfdi_institution。"})
    mode: SyncMode = field(
        default="insert_missing",
        metadata={"comment": "同步模式：insert_missing 表示目标存在则跳过；upsert 表示目标存在则更新、不存在则插入。"},
    )
    match_columns: tuple[str, ...] = field(
        default=(UID_COLUMN,),
        metadata={"comment": "判断目标表是否已有数据的字段，默认 ('uid',)，也可配置 ('trial_id', 'site_id')。"},
    )
    update_columns: tuple[str, ...] = field(
        default=(),
        metadata={"comment": "upsert 模式下目标已存在时更新的字段，例如 ('institution_name', 'address')；为空则更新公共业务字段。"},
    )
    clear_before_sync: bool = field(
        default=False,
        metadata={"comment": "同步前是否清空目标表全部数据，例如统计表全量重算后可设置为 True。"},
    )
    required_columns: tuple[str, ...] = field(
        default=(),
        metadata={"comment": "同步前必须存在的字段，例如 ('registration_number',)，缺失时当前表直接报错。"},
    )


@dataclass(frozen=True)
class SyncTableTask:
    """可选择执行的单表同步任务。"""

    name: str
    spec: TableSyncSpec
    executor: SyncTableExecutor = "generic"
    handler: SyncTableHandler | None = None
    updated_log_label: str = ""

    @classmethod
    def generic(cls, spec: TableSyncSpec, *, name: str | None = None, updated_log_label: str = "") -> Self:
        """创建通用表同步任务。

        Args:
            spec: 通用表同步策略。
            name: 表任务名称；为空时使用源表名。
            updated_log_label: 需要额外强调 updated 数量时的日志标签。

        Returns:
            通用表同步任务。
        """
        task_name = name or spec.source_table
        return cls(name=task_name, spec=spec, executor="generic", updated_log_label=updated_log_label)

    @classmethod
    def custom(
        cls,
        source_table: str,
        target_table: str,
        handler: SyncTableHandler,
        *,
        name: str | None = None,
        spec: TableSyncSpec | None = None,
    ) -> Self:
        """创建自定义执行器表任务。

        Args:
            source_table: 源 SQLite 表名。
            target_table: 目标 MySQL 表名。
            handler: 自定义同步函数。
            name: 表任务名称；为空时使用源表名。
            spec: 可选检查策略；为空时按源/目标表名构造默认策略。

        Returns:
            自定义表同步任务。
        """
        check_spec = spec or TableSyncSpec(source_table=source_table, target_table=target_table)
        task_name = name or source_table
        return cls(name=task_name, spec=check_spec, executor="custom", handler=handler)

    @property
    def source_table(self) -> str:
        """返回源表名。"""
        return self.spec.source_table

    @property
    def target_table(self) -> str:
        """返回目标表名。"""
        return self.spec.target_table


@dataclass(frozen=True)
class TableCheckResult:
    """单张表的源/目标存在性检查结果。"""

    source_table: str
    target_table: str
    source_exists: bool
    target_exists: bool


@dataclass(frozen=True)
class ColumnPlan:
    """单张表同步时的字段执行计划。"""

    common_cols: list[str]
    read_col_list: str
    insert_col_list: str
    update_cols: list[str]


def same_name_specs(table_names: tuple[str, ...] | list[str], **kwargs: Any) -> list[TableSyncSpec]:
    """将同名表列表转换为同步策略列表。

    Args:
        table_names: 源表与目标表同名的表名列表。
        **kwargs: 传给 ``TableSyncSpec`` 的额外策略参数，例如 ``mode="upsert"``。

    Returns:
        表同步策略列表。
    """
    return [TableSyncSpec(source_table=name, target_table=name, **kwargs) for name in table_names]


def same_name_tasks(table_names: tuple[str, ...] | list[str], **kwargs: Any) -> list[SyncTableTask]:
    """将同名表列表转换为通用表任务列表。

    Args:
        table_names: 源表与目标表同名的表名列表。
        **kwargs: 传给 ``TableSyncSpec`` 的额外策略参数。

    Returns:
        通用表同步任务列表。
    """
    return [SyncTableTask.generic(spec) for spec in same_name_specs(table_names, **kwargs)]


def empty_sync_result(error: int = 0) -> dict[str, int]:
    """构造标准同步统计结果。

    Args:
        error: 初始错误数。

    Returns:
        含 processed/inserted/updated/skipped/error 的统计字典。
    """
    return {"processed": 0, "inserted": 0, "updated": 0, "skipped": 0, "error": error}
