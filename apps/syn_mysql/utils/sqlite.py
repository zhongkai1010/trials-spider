"""syn_mysql 共享 SQLite 辅助函数。"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

_IDENTIFIER_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def _safe_identifier(name: str, kind: str = "标识符") -> str:
    """校验 SQL 标识符合法性，防止注入。

    Args:
        name: 待校验的表名或列名。
        kind: 标识符类型描述，用于错误信息。

    Returns:
        反引号包裹的安全标识符。

    Raises:
        ValueError: 标识符包含非法字符。
    """
    if not name or not _IDENTIFIER_RE.match(name):
        raise ValueError(f"非法{kind}: {name!r}")
    return f"`{name}`"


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
    safe_alias = _safe_identifier(db_alias, "库别名")
    safe_table = _safe_identifier(table_name, "表名")
    rows = conn.execute(f"PRAGMA {safe_alias}.table_info({safe_table})").fetchall()
    return [str(row[1]) for row in rows]


def count_table_rows(conn: sqlite3.Connection, table_name: str, db_alias: str = "main") -> int:
    """统计 SQLite 表总行数。"""
    safe_alias = _safe_identifier(db_alias, "库别名")
    safe_table = _safe_identifier(table_name, "表名")
    row = conn.execute(f"SELECT COUNT(*) FROM {safe_alias}.{safe_table}").fetchone()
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
    safe_alias = _safe_identifier(db_alias, "库别名")
    row = conn.execute(
        f"SELECT 1 FROM {safe_alias}.sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (table_name,),
    ).fetchone()
    return row is not None


def fetch_rows(
    conn: sqlite3.Connection,
    table_name: str,
    col_list: str,
    after_id: int,
    limit: int,
    db_alias: str = "main",
) -> list[sqlite3.Row]:
    """按分片读取表行（keyset 分页，按 id 升序）。"""
    safe_alias = _safe_identifier(db_alias, "库别名")
    safe_table = _safe_identifier(table_name, "表名")
    safe_cols = ", ".join(_safe_identifier(c.strip(), "列名") for c in col_list.split(",") if c.strip())
    return conn.execute(
        f"""
        SELECT {safe_cols}
        FROM {safe_alias}.{safe_table}
        WHERE id > ?
        ORDER BY id
        LIMIT ?
        """,
        (after_id, limit),
    ).fetchall()
