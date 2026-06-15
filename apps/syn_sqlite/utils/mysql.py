"""syn_sqlite 共享 MySQL 读取辅助函数。"""

from __future__ import annotations

import re
from typing import Any

import pymysql
import pymysql.cursors
from common.mysql import build_common_columns_ordered, connect_mysql, load_mysql_column_names

_IDENTIFIER_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def _safe_identifier(name: str, kind: str = "标识符") -> str:
    """校验 SQL 标识符合法性，防止注入。

    Args:
        name: 待校验的表名或列名。
        kind: 标识符类型描述，用于错误信息。

    Returns:
        反引号包装的安全标识符。

    Raises:
        ValueError: 标识符包含非法字符。
    """
    if not name or not _IDENTIFIER_RE.match(name):
        raise ValueError(f"非法{kind}: {name!r}")
    return f"`{name}`"


def _safe_col_list(common_cols: list[str]) -> str:
    """将列名列转为反引号包装的逗号分隔字符串。

    Args:
        common_cols: 列名列。

    Returns:
        反引号包装的列名字符串，如 `` `col1`, `col2` ``。
    """
    return ", ".join(_safe_identifier(c, "列名") for c in common_cols)


def connect_web_mysql(cfg: Any) -> pymysql.connections.Connection:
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


def table_exists(conn: Any, table_name: str) -> bool:
    """判断 MySQL 当前库中表是否存在。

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


def count_table_rows(conn: Any, table_name: str) -> int:
    """统计 MySQL 表总行数。

    Args:
        conn: MySQL 连接。
        table_name: 表名。

    Returns:
        总行数。
    """
    safe_table = _safe_identifier(table_name, "表名")
    with conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) AS cnt FROM {safe_table}")
        row = cur.fetchone()
    return int(row["cnt"]) if row else 0


def fetch_rows(
    conn: Any,
    table_name: str,
    col_list: str,
    offset: int,
    limit: int,
) -> list[dict[str, Any]]:
    """按分片读取 MySQL 表行（按 id 升序分页）。

    Args:
        conn: MySQL 连接。
        table_name: 表名。
        col_list: 逗号分隔列名字符串。
        offset: 偏移量。
        limit: 每页条数。

    Returns:
        行字典列表。
    """
    safe_table = _safe_identifier(table_name, "表名")
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT {col_list} FROM {safe_table} ORDER BY id LIMIT %s OFFSET %s",
            (limit, offset),
        )
        return cur.fetchall()


def fetch_existing_sync_guids(
    conn: Any,
    table_name: str,
    sync_guids: list[str],
    *,
    chunk_size: int = 900,
) -> set[str]:
    """批量查询 MySQL 源表中已存在的 sync_guid。

    Args:
        conn: MySQL 连接。
        table_name: 目标表名（SQLite 端）。
        sync_guids: 待检查的 sync_guid 列表。
        chunk_size: IN 子句每批数量。

    Returns:
        已存在于目标表中的 sync_guid 集合。
    """
    guids = [str(g).strip() for g in sync_guids if str(g or "").strip()]
    if not guids:
        return set()

    existing: set[str] = set()
    safe_table = _safe_identifier(table_name, "表名")
    with conn.cursor() as cur:
        for i in range(0, len(guids), chunk_size):
            chunk = guids[i : i + chunk_size]
            placeholders = ", ".join(["%s"] * len(chunk))
            cur.execute(
                f"SELECT sync_guid FROM {safe_table} WHERE sync_guid IN ({placeholders})",
                tuple(chunk),
            )
            rows = cur.fetchall()
            for row in rows:
                guid = row.get("sync_guid") if isinstance(row, dict) else row[0]
                if guid:
                    existing.add(str(guid))
    return existing


def fetch_existing_column_values(
    conn: Any,
    table_name: str,
    column: str,
    values: list[str],
    *,
    chunk_size: int = 900,
) -> set[str]:
    """批量查询 SQLite 目标表中指定列已存在的值（通用版）。

    Args:
        conn: SQLite 连接。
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
    safe_col = _safe_identifier(column, "列名")
    safe_table = _safe_identifier(table_name, "表名")
    with conn.cursor() as cur:
        for i in range(0, len(vals), chunk_size):
            chunk = vals[i : i + chunk_size]
            placeholders = ", ".join(["%s"] * len(chunk))
            cur.execute(
                f"SELECT {safe_col} FROM {safe_table} WHERE {safe_col} IN ({placeholders})",
                tuple(chunk),
            )
            rows = cur.fetchall()
            for row in rows:
                val = row.get(column) if isinstance(row, dict) else row[0]
                if val:
                    existing.add(str(val))
    return existing
