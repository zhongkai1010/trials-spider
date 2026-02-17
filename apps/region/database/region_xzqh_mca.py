"""region_xzqh_mca 表读写与查询工具函数.

提供:
- 批量写入接口 (insert_region_xzqh_mca_many)
- 省/市等层级查询接口, 供归类逻辑使用
"""

from typing import Any, Dict, List

from common.database import SQLiteClient


def insert_region_xzqh_mca_many(db: SQLiteClient, rows: List[Dict[str, Any]]) -> int:
    """批量插入 region_xzqh_mca，所有字段组合不重复（重复则忽略）。返回实际插入条数。"""
    if not rows:
        return 0
    sql = """
    INSERT OR IGNORE INTO region_xzqh_mca (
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


def get_distinct_provinces(db: SQLiteClient) -> List[Dict[str, Any]]:
    """返回 region_xzqh_mca 中所有去重的省份记录."""
    sql = "SELECT DISTINCT province FROM region_xzqh_mca WHERE province != ''"
    rows = db.query(sql)
    return rows


def get_distinct_prefectures_by_province(db: SQLiteClient, province_raw: str) -> List[Dict[str, Any]]:
    """按省份查询去重的地市（prefecture）列表."""
    sql = """
    SELECT DISTINCT prefecture
    FROM region_xzqh_mca
    WHERE province = ? AND prefecture != ''
    """
    rows = db.query(sql, (province_raw,))
    return rows


def get_distinct_counties_by_province_prefecture(
    db: SQLiteClient, province_raw: str, prefecture_raw: str
) -> List[Dict[str, Any]]:
    """按省、地市查询去重的区/县（county）列表."""
    sql = """
    SELECT DISTINCT county
    FROM region_xzqh_mca
    WHERE province = ? AND prefecture = ? AND county != ''
    """
    rows = db.query(sql, (province_raw, prefecture_raw))
    return rows


def get_postal_code_for_city(
    db: SQLiteClient,
    *,
    province_raw: str,
    prefecture_raw: str,
) -> str:
    """按省 + 地市获取一个非空邮编（若有多条记录，返回第一条的邮编；若无则返回空字符串）。"""
    sql = """
    SELECT postal_code
    FROM region_xzqh_mca
    WHERE province LIKE ?
      AND prefecture = ?
      AND postal_code != ''
    LIMIT 1
    """
    # 说明：region_xzqh_mca.province 可能为 "河北省（冀）"，而 unified_flat 中为 "河北省"
    # 这里使用 LIKE '河北省%' 的方式兼容括号别名等后缀。
    rows = db.query(sql, (f"{province_raw}%", prefecture_raw))
    if not rows:
        return ""
    return (rows[0].get("postal_code") or "").strip()


def get_postal_code_for_district(
    db: SQLiteClient,
    *,
    province_raw: str,
    prefecture_raw: str,
    county_raw: str,
) -> str:
    """按省 + 地市 + 区/县获取一个非空邮编（若有多条记录，返回第一条的邮编；若无则返回空字符串）。"""
    sql = """
    SELECT postal_code
    FROM region_xzqh_mca
    WHERE province LIKE ?
      AND prefecture = ?
      AND county = ?
      AND postal_code != ''
    LIMIT 1
    """
    # 同上，使用 LIKE 兼容 "河北省（冀）" 等带括号别名的写法。
    rows = db.query(sql, (f"{province_raw}%", prefecture_raw, county_raw))
    if not rows:
        return ""
    return (rows[0].get("postal_code") or "").strip()

