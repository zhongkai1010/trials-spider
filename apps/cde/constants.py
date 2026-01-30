"""CDE 应用常量：应用名、编码、数据库表字段配置等。"""
from __future__ import annotations

# 应用名称
APP_NAME: str = "CDE临床试验数据"

# 文件编码（解析 HTML 等）
FILE_ENCODING: str = "utf-8"

# 数据库锁定时的最大重试次数
CDE_DB_MAX_RETRIES: int = 5

# 数据库重试基础间隔（秒），实际延迟按 2^attempt 倍增
CDE_DB_RETRY_DELAY: float = 0.5

# cde_trials 表：插入/更新使用的字段名列表（不含 registration_number）
CDE_TRIALS_DATA_FIELDS: list[str] = [
    "first_public_info_date", "related_registration_number", "drug_name", "former_name", "drug_type",
    "acceptance_number", "indication", "professional_title", "popular_title", "trial_protocol_number",
    "latest_protocol_version", "version_date", "combined_medication", "applicant_name", "contact_name",
    "contact_landline", "contact_mobile", "contact_email", "contact_address", "contact_zip_code",
    "trial_purpose", "trial_classification", "trial_phase", "design_type", "randomization", "blinding",
    "trial_scope", "age", "gender", "healthy_volunteers", "inclusion_criteria", "exclusion_criteria",
    "test_drug", "control_drug", "primary_endpoints", "secondary_endpoints", "data_monitoring_committee",
    "insurance_for_subjects", "principal_investigator_info", "participating_institutions_info",
    "ethics_committee_info", "trial_status", "trial_status_desc",
    "target_enrollment_domestic", "target_enrollment_foreign", "current_enrollment_domestic",
    "current_enrollment_foreign", "total_actual_enrollment_domestic", "total_actual_enrollment_foreign",
    "target_enrollment", "current_enrollment", "total_actual_enrollment",
    "first_consent_date_domestic", "first_consent_date_foreign", "first_enrollment_date_domestic",
    "first_enrollment_date_foreign", "completion_date_domestic", "completion_date_foreign",
    "clinical_trial_results_summary",
]

# cde_trials 表：整型字段名集合（插入/更新时按 int 处理）
CDE_TRIALS_INT_FIELDS: frozenset[str] = frozenset({
    "target_enrollment_domestic", "target_enrollment_foreign", "current_enrollment_domestic",
    "current_enrollment_foreign", "total_actual_enrollment_domestic", "total_actual_enrollment_foreign",
})

# cde_trials_changelog 表：参与比对的跟踪字段名列表（须在 cde_trials 中存在）
CDE_TRIALS_CHANGELOG_TRACK_FIELDS: list[str] = [
    "related_registration_number",
    "former_name",
    "popular_title",
    "latest_protocol_version",
    "version_date",
    "contact_name",
    "contact_landline",
    "contact_mobile",
    "contact_email",
    "contact_address",
    "contact_zip_code",
    "inclusion_criteria",
    "exclusion_criteria",
    "insurance_for_subjects",
    "principal_investigator_info",
    "participating_institutions_info",
    "trial_status",
    "current_enrollment_domestic",
    "current_enrollment_foreign",
]

# cde_trials_changelog 表：跟踪字段中的整型字段名集合
CDE_TRIALS_CHANGELOG_INT_FIELDS: frozenset[str] = frozenset(
    {"current_enrollment_domestic", "current_enrollment_foreign"}
)
