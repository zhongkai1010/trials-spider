"""cde_trials_sponsors 表：按 (registration_number, institution_name) upsert。"""

from typing import Optional

from common.database import SQLiteClient


def upsert_cde_trials_sponsor(
    db: SQLiteClient,
    registration_number: str,
    institution_name: str,
    contact_name: Optional[str] = None,
    contact_landline: Optional[str] = None,
    contact_mobile: Optional[str] = None,
    contact_email: Optional[str] = None,
    contact_postal_address: Optional[str] = None,
    contact_postal_code: Optional[str] = None,
    *,
    commit: bool = True,
) -> None:
    """
    按 (registration_number, institution_name) upsert：有则更新（有值优先），无则新增。
    commit=False 时仅执行不提交，由调用方在批量写入后统一 commit。
    """
    rn = (registration_number or "").strip()
    inst = (institution_name or "").strip()
    if not rn or not inst:
        return

    sql = """
        INSERT INTO cde_trials_sponsors (
            registration_number,
            institution_name,
            contact_name,
            contact_landline,
            contact_mobile,
            contact_email,
            contact_postal_address,
            contact_postal_code
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(registration_number, institution_name) DO UPDATE SET
            contact_name = COALESCE(
                NULLIF(TRIM(COALESCE(excluded.contact_name, '')), ''),
                contact_name
            ),
            contact_landline = COALESCE(
                NULLIF(TRIM(COALESCE(excluded.contact_landline, '')), ''),
                contact_landline
            ),
            contact_mobile = COALESCE(
                NULLIF(TRIM(COALESCE(excluded.contact_mobile, '')), ''),
                contact_mobile
            ),
            contact_email = COALESCE(
                NULLIF(TRIM(COALESCE(excluded.contact_email, '')), ''),
                contact_email
            ),
            contact_postal_address = COALESCE(
                NULLIF(TRIM(COALESCE(excluded.contact_postal_address, '')), ''),
                contact_postal_address
            ),
            contact_postal_code = COALESCE(
                NULLIF(TRIM(COALESCE(excluded.contact_postal_code, '')), ''),
                contact_postal_code
            ),
            updated_at = CURRENT_TIMESTAMP
        """
    params = (
        rn,
        inst,
        contact_name or None,
        contact_landline or None,
        contact_mobile or None,
        contact_email or None,
        contact_postal_address or None,
        contact_postal_code or None,
    )
    if commit:
        db.execute_and_commit(sql, params)
    else:
        db.execute(sql, params)
