"""将 trials_institution_similarity.target_id 从 INTEGER 迁移为 VARCHAR(36)（存 uid）。"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT.parent / "data"
TABLE = "trials_institution_similarity"


def _column_type(conn: sqlite3.Connection, table: str, column: str) -> str | None:
    rows = conn.execute(f"PRAGMA table_info({table!r})").fetchall()
    for row in rows:
        if str(row[1]) == column:
            return str(row[2]).upper()
    return None


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (table,),
    ).fetchone()
    return row is not None


def migrate_db(db_path: Path) -> bool:
    """迁移单个 SQLite 文件；已迁移则跳过。"""
    if not db_path.is_file():
        return False
    if not _table_exists(sqlite3.connect(str(db_path)), TABLE):
        return False

    conn = sqlite3.connect(str(db_path))
    try:
        col_type = _column_type(conn, TABLE, "target_id")
        if col_type is None:
            return False
        if "CHAR" in col_type or "TEXT" in col_type:
            print(f"  跳过 {db_path.name}: target_id 已是文本类型")
            return False

        conn.execute("PRAGMA foreign_keys=OFF")
        conn.executescript(
            f"""
            CREATE TABLE {TABLE}_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_name VARCHAR NOT NULL,
                source_name_len INTEGER,
                source_province VARCHAR,
                source_city VARCHAR,
                source_district VARCHAR,
                target_name VARCHAR NOT NULL,
                target_name_len INTEGER,
                target_province VARCHAR,
                target_city VARCHAR,
                target_district VARCHAR,
                similarity FLOAT,
                source VARCHAR,
                third_party_id VARCHAR,
                target_id VARCHAR(36),
                uid VARCHAR(36) NOT NULL,
                is_deleted INTEGER NOT NULL DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            INSERT INTO {TABLE}_new (
                id, source_name, source_name_len, source_province, source_city, source_district,
                target_name, target_name_len, target_province, target_city, target_district,
                similarity, source, third_party_id, target_id,
                uid, is_deleted, created_at, updated_at
            )
            SELECT
                s.id, s.source_name, s.source_name_len, s.source_province, s.source_city, s.source_district,
                s.target_name, s.target_name_len, s.target_province, s.target_city, s.target_district,
                s.similarity, s.source, s.third_party_id,
                i.uid,
                s.uid, s.is_deleted, s.created_at, s.updated_at
            FROM {TABLE} AS s
            LEFT JOIN trials_institution AS i ON s.target_id = i.id;

            DROP TABLE {TABLE};
            ALTER TABLE {TABLE}_new RENAME TO {TABLE};

            CREATE INDEX IF NOT EXISTS idx_trials_institution_similarity_source_name ON {TABLE}(source_name);
            CREATE INDEX IF NOT EXISTS idx_trials_institution_similarity_target_id ON {TABLE}(target_id);
            CREATE INDEX IF NOT EXISTS idx_trials_institution_similarity_target_name ON {TABLE}(target_name);
            CREATE INDEX IF NOT EXISTS idx_trials_institution_similarity_third_party_id ON {TABLE}(third_party_id);
            CREATE UNIQUE INDEX IF NOT EXISTS uq_trials_institution_similarity_uid ON {TABLE}(uid);
            """
        )
        conn.commit()
        print(f"  已迁移 {db_path.name}.{TABLE}.target_id -> VARCHAR(36)")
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
