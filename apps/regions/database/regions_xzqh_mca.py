"""regions_xzqh_mca 表读写.

提供批量写入接口。插入时按「所有字段组合」唯一，重复则忽略。
"""

from typing import Any, Dict, List

from common.database import SQLiteClient


def insert_regions_xzqh_mca_many(db: SQLiteClient, rows: List[Dict[str, Any]]) -> int:
    """批量插入 regions_xzqh_mca，所有字段组合不重复（重复则忽略）。返回实际插入条数。"""
    if not rows:
        return 0
    sql = """
    INSERT OR IGNORE INTO regions_xzqh_mca (
        province, prefecture, county, seat, admin_level, type, population, area,
        area_code, postal_code, admin_division_code
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    inserted = 0
    for r in rows:
        row_tuple = (
            (r.get("province") or ""),
            (r.get("prefecture") or ""),
            (r.get("county") or ""),
            (r.get("seat") or ""),
            (r.get("admin_level") or ""),
            (r.get("type") or ""),
            (r.get("population") or ""),
            (r.get("area") or ""),
            (r.get("area_code") or ""),
            (r.get("postal_code") or ""),
            (r.get("admin_division_code") or ""),
        )
        db.execute(sql, row_tuple)
        inserted += db.cursor.rowcount if getattr(db, "cursor", None) else 0
    db.commit()
    return inserted
