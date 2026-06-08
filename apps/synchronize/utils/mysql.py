"""synchronize 共享 MySQL 辅助函数。"""

from __future__ import annotations

from typing import Any

from common.mysql import build_common_columns_ordered, connect_mysql, load_mysql_column_names


def connect_web_mysql(cfg: Any):
    """按 worker 配置连接 Web MySQL。"""
    return connect_mysql(
        host=cfg.web_db_host,
        port=cfg.web_db_port,
        user=cfg.web_db_user,
        password=cfg.web_db_password,
        database=cfg.web_db_database,
    )


def load_columns(conn: Any, table_name: str) -> list[str]:
    """读取 MySQL 表列名。"""
    return load_mysql_column_names(conn, table_name)


def truncate_table(conn: Any, table_name: str) -> int:
    """清空 MySQL 表所有数据。

    Args:
        conn: MySQL 连接。
        table_name: 目标表名。

    Returns:
        删除的行数。
    """
    with conn.cursor() as cur:
        cur.execute(f"DELETE FROM {table_name}")
        deleted = int(cur.rowcount or 0)
    conn.commit()
    return deleted


def table_exists(conn: Any, table_name: str) -> bool:
    """判断 MySQL 当前库中表是否存在.

    Args:
        conn: MySQL 连接
        table_name: 表名

    Returns:
        表存在返回 True
    """
    sql = "SELECT 1 FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s LIMIT 1"
    with conn.cursor() as cur:
        cur.execute(sql, (table_name,))
        return cur.fetchone() is not None


def build_common_columns(target_cols: list[str], source_cols: list[str]) -> list[str]:
    """按目标表顺序构建公共列。"""
    return build_common_columns_ordered(target_cols, source_cols)


def exists_one(cursor: Any, table_name: str, where_sql: str, params: tuple[Any, ...]) -> bool:
    """判断是否存在满足 where 条件的记录。"""
    cursor.execute(f"SELECT id FROM {table_name} WHERE {where_sql} LIMIT 1", params)
    return cursor.fetchone() is not None


def fetch_existing_sync_guids(
    cursor: Any,
    table_name: str,
    sync_guids: list[str],
    *,
    chunk_size: int = 900,
) -> set[str]:
    """批量查询 MySQL 目标表中已存在的 sync_guid。

    Args:
        cursor: MySQL cursor。
        table_name: 目标表名。
        sync_guids: 待检查的 sync_guid 列表。
        chunk_size: IN 子句每批数量。

    Returns:
        已存在于目标表中的 sync_guid 集合。
    """
    guids = [str(g).strip() for g in sync_guids if str(g or "").strip()]
    if not guids:
        return set()

    existing: set[str] = set()
    for i in range(0, len(guids), chunk_size):
        chunk = guids[i : i + chunk_size]
        placeholders = ", ".join(["%s"] * len(chunk))
        cursor.execute(
            f"SELECT sync_guid FROM {table_name} WHERE sync_guid IN ({placeholders})",
            tuple(chunk),
        )
        rows = cursor.fetchall()
        for row in rows:
            guid = row.get("sync_guid") if isinstance(row, dict) else row[0]
            if guid:
                existing.add(str(guid))
    return existing


def fetch_existing_column_values(
    cursor: Any,
    table_name: str,
    column: str,
    values: list[str],
    *,
    chunk_size: int = 900,
) -> set[str]:
    """批量查询 MySQL 目标表中指定列已存在的值（通用版）。

    用于同步过程中检查除 sync_guid 外的其他列是否已有重复值，
    例如 trials_standard_institution 的 name 列。

    Args:
        cursor: MySQL cursor。
        table_name: 目标表名。
        column: 要检查的列名。
        values: 待检查的值列表。
        chunk_size: IN 子句每批数量。

    Returns:
        已存在于目标表中的列值集合。
    """
    vals = [str(v).strip() for v in values if str(v or "").strip()]
    if not vals:
        return set()

    existing: set[str] = set()
    col = column.replace("`", "").replace("'", "").replace('"', "")
    for i in range(0, len(vals), chunk_size):
        chunk = vals[i : i + chunk_size]
        placeholders = ", ".join(["%s"] * len(chunk))
        cursor.execute(
            f"SELECT `{col}` FROM {table_name} WHERE `{col}` IN ({placeholders})",
            tuple(chunk),
        )
        rows = cursor.fetchall()
        for row in rows:
            val = row.get(col) if isinstance(row, dict) else row[0]
            if val:
                existing.add(str(val))
    return existing


def insert_row(cursor: Any, table_name: str, col_list: str, common_cols: list[str], row: dict[str, Any]) -> None:
    """按公共列顺序插入单行。"""
    placeholders = ", ".join(["%s"] * len(common_cols))
    cursor.execute(
        f"INSERT INTO {table_name} ({col_list}) VALUES ({placeholders})",
        tuple(row[c] for c in common_cols),
    )


def insert_rows_ignore(
    cursor: Any,
    table_name: str,
    col_list: str,
    common_cols: list[str],
    rows: list[dict[str, Any]],
) -> int:
    """批量插入多行（MySQL 侧去重）。

    使用 ``INSERT IGNORE``，依赖目标表的唯一索引/约束实现去重。

    Args:
        cursor: MySQL cursor。
        table_name: 目标表名。
        col_list: 逗号分隔列名字符串（与 common_cols 顺序一致）。
        common_cols: 公共列（按目标表列顺序）。
        rows: 待插入行（dict）。

    Returns:
        实际插入行数（忽略重复的不计入）。
    """
    if not rows:
        return 0

    placeholders = ", ".join(["%s"] * len(common_cols))
    sql = f"INSERT IGNORE INTO {table_name} ({col_list}) VALUES ({placeholders})"
    params = [tuple(row.get(c) for c in common_cols) for row in rows]
    cursor.executemany(sql, params)
    # executemany 后 rowcount 通常为插入成功的总行数（IGNORE 的重复行不计入）
    return int(getattr(cursor, "rowcount", 0) or 0)


def insert_rows(
    cursor: Any,
    table_name: str,
    col_list: str,
    common_cols: list[str],
    rows: list[dict[str, Any]],
) -> int:
    """批量插入多行（不做去重）。"""
    if not rows:
        return 0

    placeholders = ", ".join(["%s"] * len(common_cols))
    sql = f"INSERT INTO {table_name} ({col_list}) VALUES ({placeholders})"
    params = [tuple(row.get(c) for c in common_cols) for row in rows]
    cursor.executemany(sql, params)
    return int(getattr(cursor, "rowcount", 0) or 0)
