"""一次性迁移：删除 trials_investigator_project 遗留旧索引.

表由 trials_investigator_name 重命名为 trials_investigator_project 后，
旧命名索引与新 ORM 索引并存，导致 validate_schema_against_models 校验失败。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT.parent / "data"
DB_PATH = DATA_DIR / "trials-spider-investigator.db"

_LEGACY_INDEXES: dict[str, tuple[str, ...]] = {
    "trials_investigator_project": (
        "idx_trials_investigator_name_category_id",
        "idx_trials_investigator_name_category_manual_id",
        "idx_trials_investigator_name_clean_name",
        "idx_trials_investigator_name_institution_clean_name",
        "idx_trials_investigator_name_institution_name",
        "idx_trials_investigator_name_is_manual",
        "idx_trials_investigator_name_manual_clean_inst",
        "idx_trials_investigator_name_manual_id",
        "idx_trials_investigator_name_name",
        "uq_trials_investigator_name_name_institution_source_third_party_id",
        "uq_trials_investigator_name_uid",
    ),
}


def _list_indexes(conn: sqlite3.Connection, table: str) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name = ?",
        (table,),
    ).fetchall()
    return {str(name) for (name,) in rows if name and not str(name).startswith("sqlite_autoindex")}


def migrate_db(db_path: Path) -> bool:
    if not db_path.is_file():
        print(f"数据库不存在，跳过: {db_path}")
        return False

    conn = sqlite3.connect(str(db_path))
    try:
        changed = False
        for table, legacy_names in _LEGACY_INDEXES.items():
            existing = _list_indexes(conn, table)
            for idx_name in legacy_names:
                if idx_name not in existing:
                    continue
                conn.execute(f"DROP INDEX {idx_name}")
                print(f"  已删除遗留索引: {table}.{idx_name}")
                changed = True

        if not changed:
            print(f"  跳过 {db_path.name}: 无遗留索引需清理")
            return False

        conn.commit()
        print(f"  迁移完成: {db_path.name}")
        for table in _LEGACY_INDEXES:
            print(f"    {table}: {sorted(_list_indexes(conn, table))}")
        return True
    finally:
        conn.close()


def main() -> int:
    if migrate_db(DB_PATH):
        print("研究者库遗留索引清理完成。")
    else:
        print("研究者库无需清理或文件不存在。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
