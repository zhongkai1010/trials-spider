from __future__ import annotations

import sqlite3
from pathlib import Path

from common.address import load_region_json
from common.address_region import parse_address_with_region_json



def main() -> None:
    """从 spider-cfdi.db 读取地址并使用 address.json 进行解析打印结果。"""
    # 1. 加载 region_standard_flat 生成的 address.json
    address_json_path = Path(r"D:\projects\spider-trials\data\region_standard_flat\address.json")
    region_data = load_region_json(address_json_path)

    # 2. 连接 SQLite 数据库并查询 cfdi_institutions.address 字段（全量）
    db_path = Path(r"D:\projects\spider-trials\data\spider-cfdi.db")
    conn = sqlite3.connect(db_path)
    try:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute(
            """
            SELECT registration_number, institution_name, address
            FROM cfdi_institutions
            WHERE address IS NOT NULL AND TRIM(address) != ''
            """
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    total = len(rows)
    for i, row in enumerate(rows, 1):
        addr = row["address"]
        reg_no = row["registration_number"]
        inst_name = row["institution_name"]

        parsed = parse_address_with_region_json(addr, region_data)
        # 只有解析失败（无省市区信息）时才打印
        if all(x is None for x in parsed):
            print(
                f"[{i:02d}/{total:02d}] "
                f"reg_no={reg_no!r}, inst={inst_name!r}, address={addr!r} -> parsed={parsed!r}"
            )


if __name__ == "__main__":
    main()
