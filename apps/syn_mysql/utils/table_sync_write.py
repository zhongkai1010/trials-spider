"""syn_mysql 表同步写入工具。"""

from __future__ import annotations

from typing import Any

from apps.syn_mysql.utils.mysql import _safe_identifier, insert_rows_ignore
from apps.syn_mysql.utils.table_sync_keys import format_key
from common.log import Logger


def insert_rows_with_fallback(
    mysql_conn: Any,
    target_table: str,
    col_list: str,
    common_cols: list[str],
    rows: list[dict[str, Any]],
    logger: Logger,
    match_columns: tuple[str, ...],
) -> tuple[int, int]:
    """批量插入失败时逐条回退。

    Args:
        mysql_conn: MySQL 连接。
        target_table: 目标表名。
        col_list: 插入列字符串，保持兼容现有 insert_rows_ignore 参数。
        common_cols: 插入字段列表。
        rows: 待插入行。
        logger: Worker 日志对象。
        match_columns: 匹配字段，用于失败日志定位数据。

    Returns:
        ``(成功插入数, 失败数)``。
    """
    if not rows:  # 本批无新增行
        return 0, 0

    try:
        mysql_conn.begin()
        cur = mysql_conn.cursor()
        try:
            inserted = insert_rows_ignore(cur, target_table, col_list, common_cols, rows)  # 批量插入提升同步速度
        finally:
            cur.close()
        mysql_conn.commit()
        return inserted, 0
    except Exception as exc:
        mysql_conn.rollback()
        logger.warning("  批量写入失败，改为逐条回退: {}", exc)

    inserted = 0
    errors = 0
    for row in rows:  # 逐条回退定位脏数据，避免整批丢失
        try:
            mysql_conn.begin()
            cur = mysql_conn.cursor()
            try:
                inserted += insert_rows_ignore(cur, target_table, col_list, common_cols, [row])
            finally:
                cur.close()
            mysql_conn.commit()
        except Exception as exc:
            mysql_conn.rollback()
            errors += 1
            logger.warning("  单条写入失败 key={}: {}", format_key(row, match_columns), exc)
    return inserted, errors


def update_rows_with_fallback(
    mysql_conn: Any,
    target_table: str,
    match_columns: tuple[str, ...],
    update_cols: list[str],
    rows: list[dict[str, Any]],
    logger: Logger,
) -> tuple[int, int]:
    """批量更新失败时逐条回退。

    Args:
        mysql_conn: MySQL 连接。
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

    try:
        mysql_conn.begin()
        cur = mysql_conn.cursor()
        try:
            updated = update_rows_by_columns(cur, target_table, match_columns, update_cols, rows)  # 批量按策略键更新
        finally:
            cur.close()
        mysql_conn.commit()
        return updated, 0
    except Exception as exc:
        mysql_conn.rollback()
        logger.warning("  批量更新失败，改为逐条回退: {}", exc)

    updated = 0
    errors = 0
    for row in rows:  # 逐条回退定位更新失败的数据
        try:
            mysql_conn.begin()
            cur = mysql_conn.cursor()
            try:
                updated += update_rows_by_columns(cur, target_table, match_columns, update_cols, [row])
            finally:
                cur.close()
            mysql_conn.commit()
        except Exception as exc:
            mysql_conn.rollback()
            errors += 1
            logger.warning("  单条更新失败 key={}: {}", format_key(row, match_columns), exc)
    return updated, errors


def update_rows_by_columns(
    cursor: Any,
    table_name: str,
    match_columns: tuple[str, ...],
    update_cols: list[str],
    rows: list[dict[str, Any]],
) -> int:
    """按一个或多个匹配字段批量更新 MySQL 行。

    Args:
        cursor: MySQL cursor。
        table_name: 目标表名。
        match_columns: WHERE 匹配字段。
        update_cols: SET 更新字段。
        rows: 待更新行。

    Returns:
        成功执行更新的行数。
    """
    if not rows or not update_cols:  # 无数据或无字段时无需 UPDATE
        return 0

    safe_table = _safe_identifier(table_name, "表名")
    safe_set = ", ".join(f"{_safe_identifier(col, '列名')}=%s" for col in update_cols)
    safe_where = " AND ".join(f"{_safe_identifier(col, '列名')}=%s" for col in match_columns)
    sql = f"UPDATE {safe_table} SET {safe_set} WHERE {safe_where}"
    params = [tuple(row.get(col) for col in update_cols) + tuple(row.get(col) for col in match_columns) for row in rows]
    cursor.executemany(sql, params)
    return len(rows)
