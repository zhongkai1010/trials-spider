"""synchronize 共享 SQLite 辅助函数。"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any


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


def fetch_pending_rows(
    conn: sqlite3.Connection,
    table_name: str,
    col_list: str,
    start: int,
    limit: int,
    db_alias: str = "main",
) -> list[sqlite3.Row]:
    """按分片读取 is_sync=0 的待处理行。"""
    return conn.execute(
        f"""
        SELECT {col_list}
        FROM {db_alias}.{table_name}
        WHERE is_sync = 0
        ORDER BY id
        LIMIT ?
        OFFSET ?
        """,
        (limit, start),
    ).fetchall()


def mark_is_sync(
    conn: sqlite3.Connection,
    table_name: str,
    row_id: Any,
    db_alias: str = "main",
) -> None:
    """将指定行标记为 is_sync=1。"""
    conn.execute(
        f"UPDATE {db_alias}.{table_name} SET is_sync = 1 WHERE id = ?",
        (row_id,),
    )


def mark_is_sync_batch(
    conn: sqlite3.Connection,
    table_name: str,
    row_ids: list[Any],
    db_alias: str = "main",
    chunk_size: int = 900,
) -> int:
    """批量将多行标记为 is_sync=1（按 SQLite 参数数量分块）。

    Args:
        conn: SQLite 连接。
        table_name: 表名。
        row_ids: 待更新行 id 列表。
        db_alias: 数据库别名（主库为 main；ATTACH 的库为 src 等）。
        chunk_size: IN 子句每批 id 数量（避免超过 SQLite 参数限制）。

    Returns:
        受影响行数（尽力统计）。
    """
    if not row_ids:
        return 0

    affected = 0
    for i in range(0, len(row_ids), chunk_size):
        chunk = row_ids[i : i + chunk_size]
        placeholders = ", ".join(["?"] * len(chunk))
        cur = conn.execute(
            f"UPDATE {db_alias}.{table_name} SET is_sync = 1 WHERE id IN ({placeholders})",
            tuple(chunk),
        )
        # sqlite3 rowcount 在 UPDATE 时可用
        affected += int(getattr(cur, "rowcount", 0) or 0)
    return affected
