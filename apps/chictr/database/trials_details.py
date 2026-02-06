"""ctr_trials_details 表 CRUD，供 parser、institution 等 worker 使用。"""

from typing import List, Tuple

from common.database import SQLiteClient

_CTR_TRIALS_DETAILS_FIELDS: List[str] = [
    "last_refreshed_date",
    "registration_date",
    "registration_status",
    "registration_status_en",
    "public_title",
    "public_title_en",
    "english_acronym",
    "english_acronym_en",
    "scientific_title",
    "scientific_title_en",
    "study_subject_id",
    "applicant",
    "applicant_en",
    "study_leader",
    "study_leader_en",
    "applicant_phone",
    "study_leader_phone",
    "applicant_fax",
    "study_leader_fax",
    "applicant_email",
    "study_leader_email",
    "applicant_website",
    "study_leader_website",
    "applicant_address",
    "applicant_address_en",
    "study_leader_address",
    "study_leader_address_en",
    "applicant_postcode",
    "study_leader_postcode",
    "applicant_institution",
    "applicant_institution_en",
    "leader_affiliation",
    "leader_affiliation_en",
    "ethic_committee_approved",
    "ethic_committee_approved_en",
    "ethic_committee_no",
    "ethic_committee_file",
    "ethic_committee_name",
    "ethic_committee_name_en",
    "ethic_committee_approval_date",
    "ethic_committee_contact_name",
    "ethic_committee_contact_name_en",
    "ethic_committee_contact_address",
    "ethic_committee_contact_address_en",
    "ethic_committee_contact_phone",
    "ethic_committee_contact_email",
    "primary_sponsor",
    "primary_sponsor_en",
    "primary_sponsor_address",
    "primary_sponsor_address_en",
    "secondary_sponsor",
    "funding_source",
    "funding_source_en",
    "target_disease",
    "target_disease_en",
    "target_disease_code",
    "target_disease_code_en",
    "study_type",
    "study_type_en",
    "study_phase",
    "study_phase_en",
    "study_design",
    "study_design_en",
    "study_objectives",
    "study_objectives_en",
    "treatment_description",
    "treatment_description_en",
    "inclusion_criteria",
    "inclusion_criteria_en",
    "exclusion_criteria",
    "exclusion_criteria_en",
    "study_execution_start_time",
    "study_execution_end_time",
    "recruiting_start_time",
    "recruiting_end_time",
    "interventions",
    "recruitment_locations",
    "outcomes",
    "sample_collection",
    "recruiting_status",
    "recruiting_status_en",
    "participant_age",
    "gender",
    "randomization_method",
    "randomization_method_en",
    "result_publication",
    "blinding",
    "blinding_en",
    "final_results",
    "final_results_en",
    "ipd_sharing",
    "ipd_sharing_method",
    "ipd_sharing_method_en",
    "data_management",
    "data_management_en",
    "safety_committee",
    "safety_committee_en",
]


def ctr_trials_details_exists(db: SQLiteClient, registration_number: str) -> bool:
    """检查 ctr_trials_details 表中数据是否存在。"""
    r = db.execute(
        "SELECT 1 FROM ctr_trials_details WHERE registration_number = ? LIMIT 1",
        (registration_number,),
    )
    return r.fetchone() is not None


def insert_or_replace_ctr_trials_details(db: SQLiteClient, data: dict) -> bool:
    """插入或替换 ctr_trials_details（存在则更新，否则插入）。写入时 is_parsed=1。返回 True=插入，False=更新。"""
    registration_number = data.get("registration_number") or ""
    if not registration_number:
        raise ValueError("registration_number 不能为空")

    exists = ctr_trials_details_exists(db, registration_number)
    field_values = [data.get(f, "") or "" for f in _CTR_TRIALS_DETAILS_FIELDS]

    if exists:
        set_clause = ", ".join([f"{f} = ?" for f in _CTR_TRIALS_DETAILS_FIELDS])
        db.execute_and_commit(
            f"UPDATE ctr_trials_details SET {set_clause}, is_parsed = 1, updated_at = CURRENT_TIMESTAMP "
            "WHERE registration_number = ?",
            tuple(field_values) + (registration_number,),
        )
        return False
    cols = ", ".join(
        ["registration_number"] + _CTR_TRIALS_DETAILS_FIELDS + ["is_parsed", "created_at", "updated_at"]
    )
    ph = ", ".join(["?"] * (len(_CTR_TRIALS_DETAILS_FIELDS) + 1)) + ", 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP"
    db.execute_and_commit(
        f"INSERT INTO ctr_trials_details ({cols}) VALUES ({ph})",
        (registration_number,) + tuple(field_values),
    )
    return True


def update_ctr_trials_details_is_parsed(
    db: SQLiteClient, registration_number: str, is_parsed: int = 1
) -> None:
    """更新 ctr_trials_details 的 is_parsed 字段。"""
    db.execute_and_commit(
        "UPDATE ctr_trials_details SET is_parsed = ?, updated_at = CURRENT_TIMESTAMP WHERE registration_number = ?",
        (is_parsed, registration_number),
    )


def reset_all_is_parsed(db: SQLiteClient) -> int:
    """将 ctr_trials_details 全部记录的 is_parsed 置为 0。返回更新的行数。"""
    cursor = db.execute(
        "UPDATE ctr_trials_details SET is_parsed = 0, updated_at = CURRENT_TIMESTAMP",
        (),
    )
    db.commit()
    return cursor.rowcount


def count_parsed_details(db: SQLiteClient) -> int:
    """查询 ctr_trials_details 中 is_parsed=1 的记录总数。"""
    cursor = db.execute(
        "SELECT COUNT(*) FROM ctr_trials_details WHERE is_parsed = 1",
        (),
    )
    row = cursor.fetchone()
    return int(row[0]) if row else 0


def fetch_parsed_details_recruitment(
    db: SQLiteClient, limit: int, offset: int
) -> List[Tuple[str, str]]:
    """查询 is_parsed=1 的 registration_number、recruitment_locations，按 registration_number 排序分页。

    返回 [(registration_number, recruitment_locations), ...]。
    """
    cursor = db.execute(
        """
        SELECT registration_number, recruitment_locations
        FROM ctr_trials_details
        WHERE is_parsed = 1
        ORDER BY registration_number
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    )
    rows = cursor.fetchall()
    if not rows:
        return []
    return [(str(row[0] or ""), str(row[1] or "") if len(row) > 1 else "") for row in rows]


def fetch_parsed_details_investigator(
    db: SQLiteClient, limit: int, offset: int
) -> List[Tuple[str, ...]]:
    """查询 is_parsed=1 的研究负责人相关字段（中文），按 registration_number 排序分页。

    返回列表，每项为 (registration_number, study_leader, study_leader_phone,
    study_leader_fax, study_leader_email, study_leader_address, leader_affiliation)。
    """
    cursor = db.execute(
        """
        SELECT registration_number, study_leader, study_leader_phone,
               study_leader_fax, study_leader_email, study_leader_address,
               leader_affiliation
        FROM ctr_trials_details
        WHERE is_parsed = 1
        ORDER BY registration_number
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    )
    rows = cursor.fetchall()
    if not rows:
        return []
    return [
        (
            str(row[0] or ""),
            str(row[1] or "") if len(row) > 1 else "",
            str(row[2] or "") if len(row) > 2 else "",
            str(row[3] or "") if len(row) > 3 else "",
            str(row[4] or "") if len(row) > 4 else "",
            str(row[5] or "") if len(row) > 5 else "",
            str(row[6] or "") if len(row) > 6 else "",
        )
        for row in rows
    ]
