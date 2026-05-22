"""CDE 应用常量：应用名、编码、数据库表字段配置等。"""

from __future__ import annotations

import re
from configparser import ConfigParser

# 应用名称
APP_NAME: str = "药物临床试验公示信息平台"

# config.ini 中 CDE 公共节名
CDE_CONFIG_SECTION: str = "cde"


def get_target_url(config: ConfigParser, section: str = "") -> str:
    """读取 CDE 列表页 URL：先 ``[section].target_url``，否则 ``[cde].target_url``。

    Args:
        config: 已加载的 config.ini。
        section: Worker 节名（如 ``scraper``）；为空时仅读 ``[cde]``。

    Returns:
        去首尾空白后的目标 URL，未配置时为空字符串。
    """
    if section:
        url = config.get(section, "target_url", fallback="").strip()
        if url:
            return url
    return config.get(CDE_CONFIG_SECTION, "target_url", fallback="").strip()


# 文件编码（解析 HTML 等）
FILE_ENCODING: str = "utf-8"


# cde_trials 表：插入/更新使用的字段名列表（不含 registration_number）
CDE_TRIALS_DATA_FIELDS: list[str] = [
    "first_public_info_date",
    "related_registration_number",
    "drug_name",
    "former_name",
    "drug_type",
    "acceptance_number",
    "indication",
    "professional_title",
    "popular_title",
    "trial_protocol_number",
    "latest_protocol_version",
    "version_date",
    "combined_medication",
    "applicant_name",
    "contact_name",
    "contact_landline",
    "contact_mobile",
    "contact_email",
    "contact_address",
    "contact_zip_code",
    "trial_purpose",
    "trial_classification",
    "trial_phase",
    "design_type",
    "randomization",
    "blinding",
    "trial_scope",
    "age",
    "gender",
    "healthy_volunteers",
    "inclusion_criteria",
    "exclusion_criteria",
    "test_drug",
    "control_drug",
    "primary_endpoints",
    "secondary_endpoints",
    "data_monitoring_committee",
    "insurance_for_subjects",
    "principal_investigator_info",
    "participating_institutions_info",
    "ethics_committee_info",
    "trial_status",
    "trial_status_desc",
    "target_enrollment_domestic",
    "target_enrollment_foreign",
    "current_enrollment_domestic",
    "current_enrollment_foreign",
    "total_actual_enrollment_domestic",
    "total_actual_enrollment_foreign",
    "target_enrollment",
    "current_enrollment",
    "total_actual_enrollment",
    "first_consent_date_domestic",
    "first_consent_date_foreign",
    "first_enrollment_date_domestic",
    "first_enrollment_date_foreign",
    "completion_date_domestic",
    "completion_date_foreign",
    "clinical_trial_results_summary",
]

# cde_trials 表：整型字段名集合（插入/更新时按 int 处理）
CDE_TRIALS_INT_FIELDS: frozenset[str] = frozenset(
    {
        "target_enrollment_domestic",
        "target_enrollment_foreign",
        "current_enrollment_domestic",
        "current_enrollment_foreign",
        "total_actual_enrollment_domestic",
        "total_actual_enrollment_foreign",
    }
)

# 状态文件中总记录数的关键字
TOTAL_ITEMS_KEY: str = "total_items"

# 状态文件中最后更新的记录个数的关键字
LAST_UPDATED_COUNT_KEY: str = "last_updated_count"


# 检查记录文件中已检查子目录的关键字
CHECK_KEY: str = "check"

# 比较记录文件中已比较的目录对的关键字（JSON 中 pairs 键）
PAIRS_KEY: str = "pairs"

# 合并记录文件中已合并子目录的关键字
MERGED_KEY: str = "merged"

# 日期子目录名格式（8 位数字 YYYYMMDD），用于 check/compare/unregister 等
DATE_SUBDIR_PATTERN: re.Pattern[str] = re.compile(r"^\d{8}$")
