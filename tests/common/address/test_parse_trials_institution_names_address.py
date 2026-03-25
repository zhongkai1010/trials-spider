from __future__ import annotations

import sqlite3
from pathlib import Path

from common.address import load_region_json
from common.address_region import parse_address_with_region_json


def main() -> None:
    """调试 parse_address_with_region_json（默认固定数组，可切换数据库模式）。"""
    # 1. 加载 region_standard_flat 生成的 address.json
    address_json_path = Path(r"D:\projects\spider-trials\data\region_standard_flat\address.json")
    region_data = load_region_json(address_json_path)

    # 2. 调试用固定地址数组（如需调试更多样本，直接在此追加）
    addresses = [
        "广东省-广州市-黄埔区港湾路621号",
        "中国湖南省郴州市北湖区罗家井102号",
        "湖南省-长沙市-岳麓区枫林二路220号",
        "北京市朝阳区潘家园华威里25号",
    ]

    # 2'. 数据库模式（保留注释，按需切换）
    db_path = Path(r"D:\projects\spider-trials\data\spider-trials.db")
    conn = sqlite3.connect(db_path)
    try:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute(
            """
            SELECT address
            FROM trials_institution_names
            WHERE address IS NOT NULL
              AND TRIM(address) != ''
              AND is_manual = 0
              AND source = 'cde_trials'
              AND category = 'cn_pure'
            ORDER BY id
            """
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    addresses = [str(row["address"]).strip() for row in rows if str(row["address"]).strip()]

    total = len(addresses)
    for i, address in enumerate(addresses, 1):
        province, city, district = parse_address_with_region_json(address, region_data)
        print(f"[{i}/{total}] address={address!r} -> province={province!r}, city={city!r}, district={district!r}")


if __name__ == "__main__":
    main()
