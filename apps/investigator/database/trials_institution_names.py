"""trials_institution_names 表：查询函数。"""

from __future__ import annotations

from typing import Dict, Optional

from common.database import SQLiteClient

_TABLE = "trials_institution_names"


def find_trials_institution_payload_by_name(
    db: SQLiteClient,
    *,
    name: str,
) -> Optional[Dict[str, Optional[str]]]:
    """按 name 查询机构映射字段。

    Args:
        db: 主库客户端。
        name: 机构名称，精确匹配 trials_institution_names.name。

    Returns:
        命中时返回 clean_name/country/province/city/district/address 字段字典，否则返回 None。
    """
    n = (name or "").strip()
    if not n:
        return None
    rows = db.query(
        f"""
        SELECT
            clean_name,
            country,
            province,
            city,
            district,
            address
        FROM {_TABLE}
        WHERE name = ?
        LIMIT 1
        """,
        (n,),
    )
    if not rows:
        return None
    row = rows[0]
    return {
        "institution_clean_name": str(row.get("clean_name") or "").strip() or None,
        "country": str(row.get("country") or "").strip() or None,
        "province": str(row.get("province") or "").strip() or None,
        "city": str(row.get("city") or "").strip() or None,
        "district": str(row.get("district") or "").strip() or None,
        "address": str(row.get("address") or "").strip() or None,
    }
