"""cfdi_institution_changes 表：变更记录 upsert。"""

from typing import Any, Dict

from common.database import SQLiteClient


def upsert_institution_change(db: SQLiteClient, row: Dict[str, Any]) -> None:
    """按 (registration_number, source_time, compare_time) 插入或更新变更记录

    若存在相同三字段则更新，否则插入。

    Args:
        db: SQLite 客户端对象
        row: 包含以下键的字典（值可为 None，会写为 NULL 或空串由调用方约定）
            registration_number, original_path_file, compare_path_file, source_time, compare_time,
            institution_name_old, institution_name_new, institution_level_old, institution_level_new,
            address_old, address_new, other_address_old, other_address_new,
            contact_person_old, contact_person_new, contact_info_old, contact_info_new,
            first_registration_time_old, first_registration_time_new,
            registration_time_old, registration_time_new,
            registration_status_old, registration_status_new,
            registered_specialty_and_principal_investigator_old,
            registered_specialty_and_principal_investigator_new,
            supervision_inspection_info_old, supervision_inspection_info_new
    """
    rn = row.get("registration_number") or ""
    st = row.get("source_time") or ""
    ct = row.get("compare_time") or ""
    if not rn:
        return

    # 可选列：None 写为 NULL；相同值不写，由调用方置为 None
    def _opt(k: str) -> Any:
        return row.get(k)

    is_sync = 1 if int(row.get("is_sync") or 0) == 1 else 0

    sel = db.execute(
        "SELECT id FROM cfdi_institution_changes WHERE registration_number=? AND source_time=? AND compare_time=?",
        (rn, st, ct),
    )
    one = sel.fetchone()

    if one:
        uid = one[0]
        db.cursor.execute(
            """
            UPDATE cfdi_institution_changes SET
                original_path_file=?, compare_path_file=?,
                institution_name_old=?, institution_name_new=?,
                institution_level_old=?, institution_level_new=?,
                address_old=?, address_new=?,
                other_address_old=?, other_address_new=?,
                contact_person_old=?, contact_person_new=?,
                contact_info_old=?, contact_info_new=?,
                first_registration_time_old=?, first_registration_time_new=?,
                registration_time_old=?, registration_time_new=?,
                registration_status_old=?, registration_status_new=?,
                registered_specialty_and_principal_investigator_old=?,
                registered_specialty_and_principal_investigator_new=?,
                supervision_inspection_info_old=?, supervision_inspection_info_new=?,
                is_sync=?
            WHERE id=?
            """,
            (
                _opt("original_path_file"),
                _opt("compare_path_file"),
                _opt("institution_name_old"),
                _opt("institution_name_new"),
                _opt("institution_level_old"),
                _opt("institution_level_new"),
                _opt("address_old"),
                _opt("address_new"),
                _opt("other_address_old"),
                _opt("other_address_new"),
                _opt("contact_person_old"),
                _opt("contact_person_new"),
                _opt("contact_info_old"),
                _opt("contact_info_new"),
                _opt("first_registration_time_old"),
                _opt("first_registration_time_new"),
                _opt("registration_time_old"),
                _opt("registration_time_new"),
                _opt("registration_status_old"),
                _opt("registration_status_new"),
                _opt("registered_specialty_and_principal_investigator_old"),
                _opt("registered_specialty_and_principal_investigator_new"),
                _opt("supervision_inspection_info_old"),
                _opt("supervision_inspection_info_new"),
                is_sync,
                uid,
            ),
        )
    else:
        db.cursor.execute(
            """
            INSERT INTO cfdi_institution_changes (
                registration_number, original_path_file, compare_path_file,
                source_time, compare_time,
                institution_name_old, institution_name_new,
                institution_level_old, institution_level_new,
                address_old, address_new,
                other_address_old, other_address_new,
                contact_person_old, contact_person_new,
                contact_info_old, contact_info_new,
                first_registration_time_old, first_registration_time_new,
                registration_time_old, registration_time_new,
                registration_status_old, registration_status_new,
                registered_specialty_and_principal_investigator_old,
                registered_specialty_and_principal_investigator_new,
                supervision_inspection_info_old, supervision_inspection_info_new,
                is_sync
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                rn,
                _opt("original_path_file"),
                _opt("compare_path_file"),
                st,
                ct,
                _opt("institution_name_old"),
                _opt("institution_name_new"),
                _opt("institution_level_old"),
                _opt("institution_level_new"),
                _opt("address_old"),
                _opt("address_new"),
                _opt("other_address_old"),
                _opt("other_address_new"),
                _opt("contact_person_old"),
                _opt("contact_person_new"),
                _opt("contact_info_old"),
                _opt("contact_info_new"),
                _opt("first_registration_time_old"),
                _opt("first_registration_time_new"),
                _opt("registration_time_old"),
                _opt("registration_time_new"),
                _opt("registration_status_old"),
                _opt("registration_status_new"),
                _opt("registered_specialty_and_principal_investigator_old"),
                _opt("registered_specialty_and_principal_investigator_new"),
                _opt("supervision_inspection_info_old"),
                _opt("supervision_inspection_info_new"),
                is_sync,
            ),
        )
    db.conn.commit()
