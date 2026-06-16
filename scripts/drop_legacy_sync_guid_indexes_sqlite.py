"""删除 SQLite 库中 sync_guid 列重命名后遗留的 uq_*_sync_guid 索引，并补齐 uq_*_uid。"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"

LEGACY_INDEX_SUFFIX = "_sync_guid"
EXPECTED_UID_INDEX_SUFFIX = "_uid"


def _list_tables(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return [str(r[0]) for r in rows]


def _table_has_column(conn: sqlite3.Connection, table: str, column: str) -> bool:
    rows = conn.execute(f"PRAGMA table_info({table!r})").fetchall()
    return any(str(r[1]) == column for r in rows)


def _list_indexes(conn: sqlite3.Connection, table: str) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name = ?",
        (table,),
    ).fetchall()
    return [str(r[0]) for r in rows if not str(r[0]).startswith("sqlite_autoindex")]


def _expected_uid_index_name(table: str) -> str:
    return f"uq_{table}{EXPECTED_UID_INDEX_SUFFIX}"


def migrate_db(db_path: Path) -> list[str]:
    """迁移单个 SQLite 文件，返回变更说明列表。"""
    if not db_path.is_file():
        return []

    changes: list[str] = []
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("PRAGMA foreign_keys=OFF")
        for table in _list_tables(conn):
            if not _table_has_column(conn, table, "uid"):
                continue

            indexes = _list_indexes(conn, table)
            expected = _expected_uid_index_name(table)

            for idx_name in indexes:
                if not idx_name.endswith(LEGACY_INDEX_SUFFIX):
                    continue
                conn.execute(f'DROP INDEX IF EXISTS "{idx_name}"')
                changes.append(f"{table}: drop {idx_name}")

            indexes = _list_indexes(conn, table)
            if expected not in indexes:
                conn.execute(
                    f'CREATE UNIQUE INDEX IF NOT EXISTS "{expected}" ON "{table}" (uid)'
                )
                changes.append(f"{table}: create {expected}")

        conn.commit()
    finally:
        conn.close()
    return changes


def main() -> int:
    if not DATA_DIR.is_dir():
        print(f"数据目录不存在: {DATA_DIR}", file=sys.stderr)
        return 1

    db_files = sorted(DATA_DIR.glob("*.db"))
    if not db_files:
        print(f"未找到 SQLite 文件: {DATA_DIR}")
        return 0

    total = 0
    for db_path in db_files:
        changes = migrate_db(db_path)
        if changes:
            print(f"{db_path.name}:")
            for item in changes:
                print(f"  - {item}")
            total += len(changes)
        else:
            print(f"{db_path.name}: 无需迁移")

    print(f"完成，共处理 {total} 项索引变更。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
