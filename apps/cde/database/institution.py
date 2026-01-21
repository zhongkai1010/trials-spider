"""cde_trials_institutions 表：按 (registration_number, institution_name) upsert。"""

from typing import Optional

from common.sqlite import SQLiteClient

from utils.common import prefer_value


def upsert_cde_trials_institution(
    db: SQLiteClient,
    registration_number: str,
    institution_name: str,
    is_lead_unit: int,
    country_or_region: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    postal_address: Optional[str] = None,
) -> None:
    """
    按 (registration_number, institution_name) 查询，有则更新（有值优先），无则新增。
    """
    rn = (registration_number or "").strip()
    name = (institution_name or "").strip()
    if not rn or not name:
        return
    db.execute(
        "SELECT id, is_lead_unit, country_or_region, province, city, postal_address "
        "FROM cde_trials_institutions WHERE registration_number = ? AND institution_name = ?",
        (rn, name),
    )
    row = db.fetchone()
    if row:
        old = dict(row)
        is_lead_unit_final = 1 if (is_lead_unit == 1 or (old.get("is_lead_unit") or 0) == 1) else 0
        country_f = prefer_value(country_or_region, old.get("country_or_region"))
        province_f = prefer_value(province, old.get("province"))
        city_f = prefer_value(city, old.get("city"))
        addr_f = prefer_value(postal_address, old.get("postal_address"))
        db.execute_and_commit(
            """UPDATE cde_trials_institutions SET
               is_lead_unit = ?, country_or_region = ?, province = ?, city = ?, postal_address = ?,
               updated_at = CURRENT_TIMESTAMP
               WHERE id = ?""",
            (is_lead_unit_final, country_f, province_f, city_f, addr_f, old["id"]),
        )
    else:
        db.execute_and_commit(
            """INSERT INTO cde_trials_institutions (
               registration_number, institution_name, is_lead_unit, country_or_region, province, city, postal_address
               ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (rn, name, 1 if is_lead_unit == 1 else 0, country_or_region, province, city, postal_address),
        )
