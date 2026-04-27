"""cde_trials_investigators 表：按 (registration_number, institution_name, name) upsert。"""

from typing import Optional

from common.database import SQLiteClient


def upsert_cde_trials_investigator(
    db: SQLiteClient,
    registration_number: str,
    institution_name: str,
    name: str,
    degree: Optional[str] = None,
    professional_title: Optional[str] = None,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    postal_address: Optional[str] = None,
    postal_code: Optional[str] = None,
    country_or_region: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    is_principal_investigator: int = 0,
    *,
    commit: bool = True,
) -> None:
    """
    按 (registration_number, institution_name, name) upsert：有则更新
    （有值优先；is_principal_investigator 曾为 1 则保持 1），无则新增。
    commit=False 时仅执行不提交，由调用方在批量写入后统一 commit。
    """
    rn = (registration_number or "").strip()
    inst = (institution_name or "").strip()
    nm = (name or "").strip()
    if not rn or not inst or not nm:
        return

    sql = """
        INSERT INTO cde_trials_investigators (
            registration_number,
            institution_name,
            name,
            degree,
            professional_title,
            phone,
            email,
            postal_address,
            postal_code,
            country_or_region,
            province,
            city,
            is_principal_investigator
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(registration_number, institution_name, name) DO UPDATE SET
            degree = COALESCE(
                NULLIF(TRIM(COALESCE(excluded.degree, '')), ''),
                degree
            ),
            professional_title = COALESCE(
                NULLIF(TRIM(COALESCE(excluded.professional_title, '')), ''),
                professional_title
            ),
            phone = COALESCE(
                NULLIF(TRIM(COALESCE(excluded.phone, '')), ''),
                phone
            ),
            email = COALESCE(
                NULLIF(TRIM(COALESCE(excluded.email, '')), ''),
                email
            ),
            postal_address = COALESCE(
                NULLIF(TRIM(COALESCE(excluded.postal_address, '')), ''),
                postal_address
            ),
            postal_code = COALESCE(
                NULLIF(TRIM(COALESCE(excluded.postal_code, '')), ''),
                postal_code
            ),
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
            is_principal_investigator = CASE
                WHEN is_principal_investigator = 1 OR excluded.is_principal_investigator = 1
                THEN 1 ELSE 0 END,
            updated_at = CURRENT_TIMESTAMP
        """
    params = (
        rn,
        inst,
        nm,
        degree or None,
        professional_title or None,
        phone or None,
        email or None,
        postal_address or None,
        postal_code or None,
        country_or_region or None,
        province or None,
        city or None,
        1 if is_principal_investigator == 1 else 0,
    )
    if commit:
        db.execute_and_commit(sql, params)
    else:
        db.execute(sql, params)
