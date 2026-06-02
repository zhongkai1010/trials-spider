"""一次性迁移：trials_company_name 唯一键由 (name, third_party_id, source) 改为 (third_party_id, source)。

用法（在项目根目录）::

    python scripts/company/migrate_trials_company_name_unique_key.py
    python scripts/company/migrate_trials_company_name_unique_key.py --db data/trials-spider.db

迁移前请备份数据库。同一 (third_party_id, source) 多行时保留 id 最大的一条。
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

OLD_INDEX = "uq_trial_company_name_name_third_party_id_source"
NEW_INDEX = "uq_trial_company_name_third_party_id_source"
TABLE = "trials_company_name"
TABLE_NEW = "trials_company_name__migrate_new"


def _index_names(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name=?",
        (TABLE,),
    ).fetchall()
    return {str(r[0]) for r in rows}


def _already_migrated(conn: sqlite3.Connection) -> bool:
    names = _index_names(conn)
    return NEW_INDEX in names and OLD_INDEX not in names


def migrate(db_path: Path) -> None:
    """执行表重建与数据去重迁移。"""
    if not db_path.is_file():
        raise FileNotFoundError(f"数据库不存在: {db_path}")

    conn = sqlite3.connect(str(db_path))
    try:
        if _already_migrated(conn):
            print(f"已迁移，跳过: {db_path}")
            return

        conn.execute(f"DROP TABLE IF EXISTS {TABLE_NEW}")

        dup_count = conn.execute(
            f"""
            SELECT COUNT(*) FROM (
                SELECT COALESCE(third_party_id, ''), COALESCE(source, '')
                FROM {TABLE}
                GROUP BY COALESCE(third_party_id, ''), COALESCE(source, '')
                HAVING COUNT(*) > 1
            )
            """
        ).fetchone()[0]
        if dup_count:
            print(f"发现 {dup_count} 组 (third_party_id, source) 重复，将保留每组 id 最大行")

        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute(
            f"""
            CREATE TABLE {TABLE_NEW} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name VARCHAR NOT NULL,
                clean_name VARCHAR,
                category VARCHAR,
                country VARCHAR,
                province VARCHAR,
                city VARCHAR,
                district VARCHAR,
                address VARCHAR,
                event_date VARCHAR,
                event_summary VARCHAR,
                source VARCHAR,
                third_party_id VARCHAR,
                is_manual INTEGER NOT NULL DEFAULT 0,
                sync_guid VARCHAR(36) NOT NULL UNIQUE,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (third_party_id, source)
            )
            """
        )
        conn.execute(
            f"""
            INSERT INTO {TABLE_NEW} (
                id, name, clean_name, category, country, province, city, district, address,
                event_date, event_summary, source, third_party_id, is_manual, sync_guid,
                created_at, updated_at
            )
            SELECT
                t.id, t.name, t.clean_name, t.category, t.country, t.province, t.city,
                t.district, t.address, t.event_date, t.event_summary, t.source,
                t.third_party_id, t.is_manual, t.sync_guid, t.created_at, t.updated_at
            FROM {TABLE} t
            WHERE t.id IN (
                SELECT MAX(id)
                FROM {TABLE}
                GROUP BY COALESCE(third_party_id, ''), COALESCE(source, '')
            )
            """
        )
        old_count = conn.execute(f"SELECT COUNT(*) FROM {TABLE}").fetchone()[0]
        new_count = conn.execute(f"SELECT COUNT(*) FROM {TABLE_NEW}").fetchone()[0]
        if old_count != new_count:
            print(f"警告: 迁前行数 {old_count}，迁后 {new_count}（去重删除 {old_count - new_count} 行）")

        conn.execute(f"DROP TABLE {TABLE}")
        conn.execute(f"ALTER TABLE {TABLE_NEW} RENAME TO {TABLE}")

        for idx_sql in (
            "CREATE INDEX idx_tcn_name ON trials_company_name (name)",
            "CREATE INDEX idx_tcn_clean_name ON trials_company_name (clean_name)",
            "CREATE INDEX idx_tcn_category ON trials_company_name (category)",
            "CREATE INDEX idx_tcn_is_manual ON trials_company_name (is_manual)",
            "CREATE INDEX idx_tcn_source ON trials_company_name (source)",
            "CREATE INDEX idx_tcn_third_party_id ON trials_company_name (third_party_id)",
            "CREATE INDEX idx_tcn_category_is_manual ON trials_company_name (category, is_manual)",
            "CREATE INDEX idx_tcn_is_manual_id ON trials_company_name (is_manual, id)",
            "CREATE INDEX idx_tcn_is_manual_clean_name ON trials_company_name (is_manual, clean_name)",
            f"CREATE UNIQUE INDEX {NEW_INDEX} ON trials_company_name (third_party_id, source)",
        ):
            conn.execute(idx_sql)

        conn.execute("PRAGMA foreign_keys=ON")
        conn.commit()
        print(f"迁移完成: {db_path} -> 唯一键 ({NEW_INDEX})")
    except Exception:
        conn.rollback()
        conn.execute(f"DROP TABLE IF EXISTS {TABLE_NEW}")
        conn.commit()
        raise
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="迁移 trials_company_name 唯一键")
    parser.add_argument(
        "--db",
        default="data/trials-spider.db",
        help="trials-spider 主库路径（默认 data/trials-spider.db）",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    db_path = Path(args.db)
    if not db_path.is_absolute():
        db_path = root / db_path
    try:
        migrate(db_path)
    except Exception as exc:
        print(f"迁移失败: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
