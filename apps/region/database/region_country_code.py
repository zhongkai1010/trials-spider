"""region_country_code 表读写.

以中文简称（name_zh）为唯一键：已存在则更新，不存在则新增。
"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient

_INSERT_SQL = """
INSERT INTO region_country_code (
    name_zh, name_en, iso2, iso3, numeric_code, phone_code, domain_suffix, remark, icon
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

_UPDATE_SQL = """
UPDATE region_country_code SET
    name_en = ?, iso2 = ?, iso3 = ?, numeric_code = ?, phone_code = ?,
    domain_suffix = ?, remark = ?, icon = ?, updated_at = CURRENT_TIMESTAMP
WHERE name_zh = ?
"""


def upsert_region_country_code_many(
    db: SQLiteClient, rows: List[Dict[str, Any]]
) -> Tuple[int, int]:
    """按中文简称（name_zh）唯一：已存在则更新，不存在则新增。

    Args:
        db: 数据库客户端。
        rows: 字典列表，键为 name_zh, name_en, iso2, iso3, numeric_code, phone_code,
              domain_suffix, remark, icon。

    Returns:
        (新增条数, 更新条数)。
    """
    if not rows:
        return (0, 0)
    inserted = 0
    updated = 0
    for r in rows:
        name_zh = (r.get("name_zh") or "").strip()
        if not name_zh:
            continue
        name_en = r.get("name_en") or ""
        iso2 = r.get("iso2") or ""
        iso3 = r.get("iso3") or ""
        numeric_code = r.get("numeric_code") or ""
        phone_code = r.get("phone_code") or ""
        domain_suffix = r.get("domain_suffix") or ""
        remark = r.get("remark") or ""
        icon = r.get("icon") or ""

        db.execute("SELECT id FROM region_country_code WHERE name_zh = ?", (name_zh,))
        cursor = getattr(db, "cursor", None)
        existing = cursor.fetchone() if cursor else None
        if existing:
            db.execute(
                _UPDATE_SQL,
                (name_en, iso2, iso3, numeric_code, phone_code, domain_suffix, remark, icon, name_zh),
            )
            updated += 1
        else:
            db.execute(
                _INSERT_SQL,
                (name_zh, name_en, iso2, iso3, numeric_code, phone_code, domain_suffix, remark, icon),
            )
            inserted += 1
    db.commit()
    return (inserted, updated)


def count_region_country_code(db: SQLiteClient) -> int:
    """返回 region_country_code 总记录数。"""
    db.execute("SELECT COUNT(*) FROM region_country_code")
    cursor = getattr(db, "cursor", None)
    row = cursor.fetchone() if cursor else None
    return int(row[0]) if row and row[0] is not None else 0


def get_region_country_code_basic_rows(db: SQLiteClient) -> List[Dict[str, Any]]:
    """返回用于归类的基础字段行列表。"""
    rows = db.query(
        """
        SELECT name_zh, name_en, iso2, iso3, numeric_code, phone_code, domain_suffix
        FROM region_country_code
        """
    )
    return rows
