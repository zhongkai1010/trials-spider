"""一次性迁移：trials_drug_name 增加 company_clean_name 列."""

from __future__ import annotations

import sqlite3
from pathlib import Path

DB_PATH = Path(r"D:\projects\trials\data\trials-spider-drug.db")
TABLE = "trials_drug_name"
COLUMN = "company_clean_name"


def main() -> None:
    if not DB_PATH.exists():
        print(f"数据库不存在，跳过: {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(f"PRAGMA table_info({TABLE})")
    columns = {row[1] for row in cur.fetchall()}
    print("迁移前列:", sorted(columns))

    if COLUMN not in columns:
        cur.execute(f"ALTER TABLE {TABLE} ADD COLUMN {COLUMN} VARCHAR")
        print(f"已新增列: {COLUMN}")

    cur.execute(
        f"UPDATE {TABLE} "
        f"SET {COLUMN} = company_name "
        f"WHERE ({COLUMN} IS NULL OR TRIM({COLUMN}) = '') "
        f"AND company_name IS NOT NULL AND TRIM(company_name) != ''"
    )
    print(f"已回填历史数据: {cur.rowcount} 行")

    conn.commit()
    cur.execute(f"PRAGMA table_info({TABLE})")
    print("迁移后列:", [row[1] for row in cur.fetchall()])
    conn.close()


if __name__ == "__main__":
    main()
