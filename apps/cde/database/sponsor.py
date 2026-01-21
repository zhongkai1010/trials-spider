"""cde_trials_sponsors 表：按 (registration_number, institution_name) upsert。"""

from typing import Optional

from common.sqlite import SQLiteClient

from utils.common import prefer_value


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
) -> None:
    """
    按 (registration_number, institution_name) 查询，有则更新（有值优先），无则新增。
    """
    rn = (registration_number or "").strip()
    inst = (institution_name or "").strip()
    if not rn or not inst:
        return

    db.execute(
        "SELECT id, contact_name, contact_landline, contact_mobile, contact_email, "
        "contact_postal_address, contact_postal_code FROM cde_trials_sponsors "
        "WHERE registration_number = ? AND institution_name = ?",
        (rn, inst),
    )
    row = db.fetchone()
    if row:
        old = dict(row)
        cn_f = prefer_value(contact_name, old.get("contact_name"))
        cl_f = prefer_value(contact_landline, old.get("contact_landline"))
        cm_f = prefer_value(contact_mobile, old.get("contact_mobile"))
        ce_f = prefer_value(contact_email, old.get("contact_email"))
        cpa_f = prefer_value(contact_postal_address, old.get("contact_postal_address"))
        cpc_f = prefer_value(contact_postal_code, old.get("contact_postal_code"))
        db.execute_and_commit(
            """UPDATE cde_trials_sponsors SET
               contact_name = ?, contact_landline = ?, contact_mobile = ?, contact_email = ?,
               contact_postal_address = ?, contact_postal_code = ?,
               updated_at = CURRENT_TIMESTAMP
               WHERE id = ?""",
            (cn_f, cl_f, cm_f, ce_f, cpa_f, cpc_f, old["id"]),
        )
    else:
        db.execute_and_commit(
            """INSERT INTO cde_trials_sponsors (
               registration_number, institution_name, contact_name, contact_landline, contact_mobile,
               contact_email, contact_postal_address, contact_postal_code
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (rn, inst, contact_name or None, contact_landline or None, contact_mobile or None,
             contact_email or None, contact_postal_address or None, contact_postal_code or None),
        )
