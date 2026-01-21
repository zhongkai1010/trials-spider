"""cde_trials_investigators 表：按 (registration_number, institution_name, name) upsert。"""

from typing import Optional

from common.sqlite import SQLiteClient

from utils.common import prefer_value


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
) -> None:
    """
    按 (registration_number, institution_name, name) 查询，有则更新（有值优先），无则新增。
    is_principal_investigator：1 表示主要研究者，0 表示非主要研究者；若曾为 1 则保持 1。
    """
    rn = (registration_number or "").strip()
    inst = (institution_name or "").strip()
    nm = (name or "").strip()
    if not rn or not inst or not nm:
        return

    db.execute(
        "SELECT id, degree, professional_title, phone, email, postal_address, postal_code, "
        "country_or_region, province, city, is_principal_investigator FROM cde_trials_investigators "
        "WHERE registration_number = ? AND institution_name = ? AND name = ?",
        (rn, inst, nm),
    )
    row = db.fetchone()
    if row:
        old = dict(row)
        degree_f = prefer_value(degree, old.get("degree"))
        title_f = prefer_value(professional_title, old.get("professional_title"))
        phone_f = prefer_value(phone, old.get("phone"))
        email_f = prefer_value(email, old.get("email"))
        addr_f = prefer_value(postal_address, old.get("postal_address"))
        code_f = prefer_value(postal_code, old.get("postal_code"))
        country_f = prefer_value(country_or_region, old.get("country_or_region"))
        prov_f = prefer_value(province, old.get("province"))
        city_f = prefer_value(city, old.get("city"))
        is_principal_final = 1 if (is_principal_investigator == 1 or (old.get("is_principal_investigator") or 0) == 1) else 0
        db.execute_and_commit(
            """UPDATE cde_trials_investigators SET
               degree = ?, professional_title = ?, phone = ?, email = ?,
               postal_address = ?, postal_code = ?, country_or_region = ?, province = ?, city = ?,
               is_principal_investigator = ?, updated_at = CURRENT_TIMESTAMP
               WHERE id = ?""",
            (degree_f, title_f, phone_f, email_f, addr_f, code_f, country_f, prov_f, city_f, is_principal_final, old["id"]),
        )
    else:
        db.execute_and_commit(
            """INSERT INTO cde_trials_investigators (
               registration_number, institution_name, name, degree, professional_title,
               phone, email, postal_address, postal_code, country_or_region, province, city, is_principal_investigator
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (rn, inst, nm, degree or None, professional_title or None, phone or None, email or None,
             postal_address or None, postal_code or None, country_or_region or None, province or None, city or None,
             1 if is_principal_investigator == 1 else 0),
        )
