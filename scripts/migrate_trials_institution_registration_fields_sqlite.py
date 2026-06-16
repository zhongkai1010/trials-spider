"""为 trials_institution 表补齐登记时间、数据来源、登记状态三列。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT.parent / "data"
TABLE = "trials_institution"

_NEW_COLUMNS: tuple[tuple[str, str], ...] = (
    ("registration_time", "VARCHAR"),
    ("source", "VARCHAR"),
    ("registration_status", "VARCHAR"),
)


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (table,),
    ).fetchone()
    return row is not None


def _existing_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table!r})").fetchall()
    return {str(row[1]) for row in rows}


def migrate_db(db_path: Path) -> bool:
    """迁移单个 SQLite 文件；无变更则跳过。"""
    if not db_path.is_file():
        return False

    conn = sqlite3.connect(str(db_path))
    try:
        if not _table_exists(conn, TABLE):
            return False

        existing = _existing_columns(conn, TABLE)
        added: list[str] = []
        for col_name, col_type in _NEW_COLUMNS:
            if col_name in existing:
                continue
            conn.execute(f"ALTER TABLE {TABLE} ADD COLUMN {col_name} {col_type}")
            added.append(col_name)

        if not added:
            print(f"  跳过 {db_path.name}: 列已存在")
            return False

        conn.commit()
        print(f"  已迁移 {db_path.name}.{TABLE}: 新增 {', '.join(added)}")
        return True
    finally:
        conn.close()


def main() -> int:
    targets = sorted(DATA_DIR.glob("*.db")) if DATA_DIR.is_dir() else []
    if not targets:
        print(f"未找到 SQLite 文件: {DATA_DIR}")
        return 0

    migrated = 0
    for db_path in targets:
        if migrate_db(db_path):
            migrated += 1

    print(f"完成，共迁移 {migrated} 个库。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
