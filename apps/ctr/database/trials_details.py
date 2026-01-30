"""ctr_trials_details 表 CRUD。"""

from typing import List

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
    r = db.execute("SELECT 1 FROM ctr_trials_details WHERE registration_number = ? LIMIT 1", (registration_number,))
    return r.fetchone() is not None


def insert_or_replace_ctr_trials_details(db: SQLiteClient, data: dict) -> bool:
    """插入或替换 ctr_trials_details（存在则更新，否则插入）。返回 True=插入，False=更新。"""
    registration_number = data.get("registration_number") or ""
    if not registration_number:
        raise ValueError("registration_number 不能为空")

    exists = ctr_trials_details_exists(db, registration_number)
    field_values = [data.get(f, "") or "" for f in _CTR_TRIALS_DETAILS_FIELDS]

    if exists:
        set_clause = ", ".join([f"{f} = ?" for f in _CTR_TRIALS_DETAILS_FIELDS])
        db.execute_and_commit(
            f"UPDATE ctr_trials_details SET {set_clause}, is_parsed = 1, updated_at = CURRENT_TIMESTAMP WHERE registration_number = ?",
            tuple(field_values) + (registration_number,),
        )
        return False
    else:
        cols = ", ".join(["registration_number"] + _CTR_TRIALS_DETAILS_FIELDS + ["is_parsed", "created_at", "updated_at"])
        ph = ", ".join(["?"] * (len(_CTR_TRIALS_DETAILS_FIELDS) + 1)) + ", 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP"
        db.execute_and_commit(
            f"INSERT INTO ctr_trials_details ({cols}) VALUES ({ph})",
            (registration_number,) + tuple(field_values),
        )
        return True


def update_ctr_trials_details_is_parsed(db: SQLiteClient, registration_number: str, is_parsed: int = 1) -> None:
    """更新 ctr_trials_details 的 is_parsed 字段。"""
    db.execute_and_commit("UPDATE ctr_trials_details SET is_parsed = ? WHERE registration_number = ?", (is_parsed, registration_number))
