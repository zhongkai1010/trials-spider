"""synchronize 共享 SQLite 辅助函数。"""

from __future__ import annotations

import sqlite3
from pathlib import Path


def open_sqlite(db_path: str | Path, busy_timeout_ms: int = 60000, use_wal: bool = True) -> sqlite3.Connection:
    """打开 SQLite 连接并设置 row_factory/WAL/busy_timeout。"""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    if use_wal:
        conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(f"PRAGMA busy_timeout={busy_timeout_ms}")
    return conn


def source_uri(db_path: str | Path) -> str:
    """将路径规范化为 ATTACH 可用 URI（Windows 反斜杠转正斜杠）。"""
    return str(db_path).replace("\\", "/")


def load_columns(conn: sqlite3.Connection, table_name: str, db_alias: str = "main") -> list[str]:
    """读取 SQLite 表列名。"""
    rows = conn.execute(f"PRAGMA {db_alias}.table_info({table_name})").fetchall()
    return [str(row[1]) for row in rows]


def count_table_rows(conn: sqlite3.Connection, table_name: str, db_alias: str = "main") -> int:
    """统计 SQLite 表总行数。"""
    row = conn.execute(f"SELECT COUNT(*) FROM {db_alias}.{table_name}").fetchone()
    return int(row[0]) if row else 0


def table_exists(conn: sqlite3.Connection, table_name: str, db_alias: str = "main") -> bool:
    """判断 SQLite 表是否存在.

    Args:
        conn: SQLite 连接
        table_name: 表名
        db_alias: 库别名, 默认 main

    Returns:
        表存在返回 True
    """
    row = conn.execute(
        f"SELECT 1 FROM {db_alias}.sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (table_name,),
    ).fetchone()
    return row is not None


def fetch_rows(
    conn: sqlite3.Connection,
    table_name: str,
    col_list: str,
    offset: int,
    limit: int,
    db_alias: str = "main",
) -> list[sqlite3.Row]:
    """按分片读取表行（按 id 升序分页）。"""
    return conn.execute(
        f"""
        SELECT {col_list}
        FROM {db_alias}.{table_name}
        ORDER BY id
        LIMIT ?
        OFFSET ?
        """,
        (limit, offset),
    ).fetchall()
