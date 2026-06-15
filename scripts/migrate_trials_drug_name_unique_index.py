"""一次性迁移：trials_drug_name 唯一索引加入 company_name."""

from __future__ import annotations

import sqlite3
from pathlib import Path

DB_PATH = Path(r"D:\projects\trials\data\trials-spider-drug.db")
OLD_IDX = "uq_trials_drug_name_name_third_party_id_source"
NEW_IDX = "uq_trials_drug_name_name_third_party_id_source_company_name"


def main() -> None:
    if not DB_PATH.exists():
        print(f"数据库不存在，跳过: {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='trials_drug_name'")
    indexes = {row[0] for row in cur.fetchall()}
    print("迁移前索引:", sorted(indexes))

    if OLD_IDX in indexes:
        cur.execute(f"DROP INDEX {OLD_IDX}")
        print(f"已删除旧索引: {OLD_IDX}")

    if NEW_IDX not in indexes:
        cur.execute(
            f"CREATE UNIQUE INDEX {NEW_IDX} "
            "ON trials_drug_name (name, third_party_id, source, company_name)"
        )
        print(f"已创建新索引: {NEW_IDX}")

    conn.commit()
    cur.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='trials_drug_name'")
    print("迁移后索引:", sorted(row[0] for row in cur.fetchall()))
    conn.close()


if __name__ == "__main__":
    main()
