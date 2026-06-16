"""syn_sqlite 共享 SQLite 写入辅助函数。"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any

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
    """将列名列转为反引号包装的逗号分隔字符串。"""
    return ", ".join(_safe_identifier(c, "列名") for c in common_cols)


def open_sqlite(db_path: str | Path, busy_timeout_ms: int = 60000, use_wal: bool = True) -> sqlite3.Connection:
    """打开 SQLite 连接并设置 row_factory/WAL/busy_timeout。"""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    if use_wal:
        conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(f"PRAGMA busy_timeout={busy_timeout_ms}")
    return conn


def load_columns(conn: sqlite3.Connection, table_name: str) -> list[str]:
    """读取 SQLite 表列名。"""
    safe_table = _safe_identifier(table_name, "表名")
    rows = conn.execute(f"PRAGMA table_info({safe_table})").fetchall()
    return [str(row[1]) for row in rows]


def fetch_existing_column_values(
    conn: sqlite3.Connection,
    table_name: str,
    column: str,
    values: list[str],
    *,
    chunk_size: int = 900,
) -> set[str]:
    """批量查询 SQLite 目标表中指定列已存在的值。"""
    vals = [str(v).strip() for v in values if str(v or "").strip()]
    if not vals:
        return set()

    existing: set[str] = set()
    safe_col = _safe_identifier(column, "列名")
    safe_table = _safe_identifier(table_name, "表名")
    for i in range(0, len(vals), chunk_size):
        chunk = vals[i : i + chunk_size]
        placeholders = ", ".join(["?"] * len(chunk))
        rows = conn.execute(
            f"SELECT {safe_col} FROM {safe_table} WHERE {safe_col} IN ({placeholders})",
            tuple(chunk),
        ).fetchall()
        for row in rows:
            val = row[column]
            if val:
                existing.add(str(val))
    return existing


def table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    """判断 SQLite 表是否存在。

    Args:
        conn: SQLite 连接
        table_name: 表名

    Returns:
        表存在返回 True
    """
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (table_name,),
    ).fetchone()
    return row is not None


def insert_rows_ignore(
    conn: sqlite3.Connection,
    table_name: str,
    common_cols: list[str],
    rows: list[dict[str, Any]],
) -> int:
    """批量 INSERT OR IGNORE 写入 SQLite。

    使用 ``INSERT OR IGNORE``，依赖目标表的唯一约束实现去重。

    Args:
        conn: SQLite 连接。
        table_name: 目标表名。
        common_cols: 公共列（按目标表列顺序）。
        rows: 待写入行（dict）。

    Returns:
        实际写入行数。
    """
    if not rows:
        return 0

    safe_table = _safe_identifier(table_name, "表名")
    safe_cols = _safe_col_list(common_cols)
    placeholders = ", ".join(["?"] * len(common_cols))
    sql = f"INSERT OR IGNORE INTO {safe_table} ({safe_cols}) VALUES ({placeholders})"
    params = [tuple(row.get(c) for c in common_cols) for row in rows]
    conn.executemany(sql, params)
    conn.commit()
    return int(conn.total_changes or 0)


def insert_row(
    conn: sqlite3.Connection,
    table_name: str,
    common_cols: list[str],
    row: dict[str, Any],
) -> None:
    """按公共列顺序插入单行。

    Args:
        conn: SQLite 连接。
        table_name: 目标表名。
        common_cols: 公共列。
        row: 待写入行。
    """
    safe_table = _safe_identifier(table_name, "表名")
    safe_cols = _safe_col_list(common_cols)
    placeholders = ", ".join(["?"] * len(common_cols))
    conn.execute(
        f"INSERT OR IGNORE INTO {safe_table} ({safe_cols}) VALUES ({placeholders})",
        tuple(row.get(c) for c in common_cols),
    )
    conn.commit()
