"""syn_sqlite 表同步写入工具。"""

from __future__ import annotations

import sqlite3
from typing import Any

from apps.syn_sqlite.utils.sqlite import insert_rows_ignore
from apps.syn_sqlite.utils.table_sync_keys import format_key
from common.log import Logger


def insert_rows_with_fallback(
    sqlite_conn: sqlite3.Connection,
    target_table: str,
    common_cols: list[str],
    rows: list[dict[str, Any]],
    logger: Logger,
    match_columns: tuple[str, ...],
) -> tuple[int, int]:
    """批量插入失败时逐条回退。

    Args:
        sqlite_conn: SQLite 连接。
        target_table: 目标表名。
        common_cols: 插入字段列表。
        rows: 待插入行。
        logger: Worker 日志对象。
        match_columns: 匹配字段，用于失败日志定位数据。

    Returns:
        ``(成功插入数, 失败数)``。
    """
    if not rows:  # 本批无新增行
        return 0, 0

    before_changes = sqlite_conn.total_changes
    try:
        insert_rows_ignore(sqlite_conn, target_table, common_cols, rows)  # 批量插入提升同步速度
        inserted = sqlite_conn.total_changes - before_changes
        return inserted, 0
    except Exception as exc:
        sqlite_conn.rollback()
        logger.warning("  批量写入失败，改为逐条回退: {}", exc)

    inserted = 0
    errors = 0
    for row in rows:  # 逐条回退定位脏数据，避免整批丢失
        before_row_changes = sqlite_conn.total_changes
        try:
            insert_rows_ignore(sqlite_conn, target_table, common_cols, [row])
            inserted += sqlite_conn.total_changes - before_row_changes
        except Exception as exc:
            sqlite_conn.rollback()
            errors += 1
            logger.warning("  单条写入失败 key={}: {}", format_key(row, match_columns), exc)
    return inserted, errors
