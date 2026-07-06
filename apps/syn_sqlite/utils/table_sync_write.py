"""syn_sqlite 表同步写入工具。"""

from __future__ import annotations

import sqlite3
from typing import Any

from apps.syn_sqlite.utils.sqlite import _safe_identifier, insert_rows_ignore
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


def update_rows_with_fallback(
    sqlite_conn: sqlite3.Connection,
    target_table: str,
    match_columns: tuple[str, ...],
    update_cols: list[str],
    rows: list[dict[str, Any]],
    logger: Logger,
) -> tuple[int, int]:
    """批量更新失败时逐条回退。

    Args:
        sqlite_conn: SQLite 连接。
        target_table: 目标表名。
        match_columns: UPDATE WHERE 匹配字段。
        update_cols: UPDATE SET 字段。
        rows: 待更新行。
        logger: Worker 日志对象。

    Returns:
        ``(成功更新数, 失败数)``。
    """
    if not rows or not update_cols:  # 无待更新行或无更新字段时无需处理
        return 0, 0

    before_changes = sqlite_conn.total_changes
    try:
        update_rows_by_columns(sqlite_conn, target_table, match_columns, update_cols, rows)  # 批量按策略键更新
        updated = sqlite_conn.total_changes - before_changes
        return updated, 0
    except Exception as exc:
        sqlite_conn.rollback()
        logger.warning("  批量更新失败，改为逐条回退: {}", exc)

    updated = 0
    errors = 0
    for row in rows:  # 逐条回退定位更新失败的数据
        before_row_changes = sqlite_conn.total_changes
        try:
            update_rows_by_columns(sqlite_conn, target_table, match_columns, update_cols, [row])
            updated += sqlite_conn.total_changes - before_row_changes
        except Exception as exc:
            sqlite_conn.rollback()
            errors += 1
            logger.warning("  单条更新失败 key={}: {}", format_key(row, match_columns), exc)
    return updated, errors


def update_rows_by_columns(
    sqlite_conn: sqlite3.Connection,
    table_name: str,
    match_columns: tuple[str, ...],
    update_cols: list[str],
    rows: list[dict[str, Any]],
) -> None:
    """按一个或多个匹配字段批量更新 SQLite 行。

    Args:
        sqlite_conn: SQLite 连接。
        table_name: 目标表名。
        match_columns: WHERE 匹配字段。
        update_cols: SET 更新字段。
        rows: 待更新行。
    """
    if not rows or not update_cols:  # 无数据或无字段时无需 UPDATE
        return

    safe_table = _safe_identifier(table_name, "表名")
    safe_set = ", ".join(f"{_safe_identifier(col, '列名')}=?" for col in update_cols)
    safe_where = " AND ".join(f"{_safe_identifier(col, '列名')}=?" for col in match_columns)
    sql = f"UPDATE {safe_table} SET {safe_set} WHERE {safe_where}"
    params = [tuple(row.get(col) for col in update_cols) + tuple(row.get(col) for col in match_columns) for row in rows]
    sqlite_conn.executemany(sql, params)
    sqlite_conn.commit()
