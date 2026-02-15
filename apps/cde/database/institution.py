"""cde_trials_institutions 表：按 (registration_number, institution_name) upsert。"""

from typing import Optional

from common.database import SQLiteClient


def upsert_cde_trials_institution(
    db: SQLiteClient,
    registration_number: str,
    institution_name: str,
    is_lead_unit: int,
    country_or_region: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    postal_address: Optional[str] = None,
    *,
    commit: bool = True,
) -> None:
    """
    按 (registration_number, institution_name) upsert：有则更新（is_lead_unit 任一为 1 则 1；有值优先），无则新增。
    commit=False 时仅执行不提交，由调用方在批量写入后统一 commit（减少 I/O）。
    """
    rn = (registration_number or "").strip()
    name = (institution_name or "").strip()
    if not rn or not name:
        return
    sql = """
        INSERT INTO cde_trials_institutions (
        registration_number,
        institution_name,
        is_lead_unit,
        country_or_region,
        province,
        city,
        postal_address
    ) VALUES (?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(registration_number, institution_name) DO UPDATE SET
        is_lead_unit = CASE WHEN is_lead_unit = 1 OR excluded.is_lead_unit = 1 THEN 1 ELSE 0 END,
        country_or_region = COALESCE(
            NULLIF(TRIM(COALESCE(excluded.country_or_region, '')), ''),
            country_or_region
        ),
        province = COALESCE(
            NULLIF(TRIM(COALESCE(excluded.province, '')), ''),
            province
        ),
        city = COALESCE(
            NULLIF(TRIM(COALESCE(excluded.city, '')), ''),
            city
        ),
        postal_address = COALESCE(
            NULLIF(TRIM(COALESCE(excluded.postal_address, '')), ''),
            postal_address
        ),
        updated_at = CURRENT_TIMESTAMP
    """
    params = (rn, name, 1 if is_lead_unit == 1 else 0, country_or_region, province, city, postal_address)
    if commit:
        db.execute_and_commit(sql, params)
    else:
        db.execute(sql, params)
