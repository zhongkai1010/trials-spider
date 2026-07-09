"""syn_mysql 表级策略同步工具导出入口。"""

from __future__ import annotations

from apps.syn_mysql.utils.table_sync_check import check_table_specs, count_source_rows, log_table_check
from apps.syn_mysql.utils.table_sync_execute import (
    build_column_plan,
    clear_target_table,
    execute_table_sync,
    resolve_update_columns,
    split_batch_rows,
)
from apps.syn_mysql.utils.table_sync_keys import build_key, fetch_existing_keys, format_key, normalize_key_value
from apps.syn_mysql.utils.table_sync_models import (
    SYNC_CHUNK_SIZE,
    SYNC_UPDATE_EXCLUDE_COLUMNS,
    ColumnPlan,
    SyncMode,
    SyncTableExecutor,
    SyncTableHandler,
    SyncTableTask,
    TableCheckResult,
    TableSyncSpec,
    empty_sync_result,
    same_name_specs,
    same_name_tasks,
)
from apps.syn_mysql.utils.table_sync_task import (
    SyncTaskCheckResult,
    check_sync_tasks,
    execute_one_sync_task,
    execute_sync_task_pipeline,
    normalize_sync_tasks,
    parse_csv_names,
    select_sync_tasks,
)
from apps.syn_mysql.utils.table_sync_write import (
    insert_rows_with_fallback,
    update_rows_by_columns,
    update_rows_with_fallback,
)

__all__ = [
    "SYNC_CHUNK_SIZE",
    "SYNC_UPDATE_EXCLUDE_COLUMNS",
    "ColumnPlan",
    "SyncMode",
    "SyncTableExecutor",
    "SyncTableHandler",
    "SyncTableTask",
    "SyncTaskCheckResult",
    "TableCheckResult",
    "TableSyncSpec",
    "build_column_plan",
    "build_key",
    "check_table_specs",
    "check_sync_tasks",
    "clear_target_table",
    "count_source_rows",
    "empty_sync_result",
    "execute_one_sync_task",
    "execute_sync_task_pipeline",
    "execute_table_sync",
    "fetch_existing_keys",
    "format_key",
    "insert_rows_with_fallback",
    "log_table_check",
    "normalize_sync_tasks",
    "normalize_key_value",
    "parse_csv_names",
    "resolve_update_columns",
    "select_sync_tasks",
    "same_name_specs",
    "same_name_tasks",
    "split_batch_rows",
    "update_rows_by_columns",
    "update_rows_with_fallback",
]
