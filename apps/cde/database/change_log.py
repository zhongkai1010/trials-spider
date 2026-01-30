"""CDE 试验变更日志数据库操作模块

提供变更日志的数据库操作函数。
"""

from typing import Any, Dict

from common.database import SQLiteClient


def upsert_cde_trials_change_log(db: SQLiteClient, row: Dict[str, Any]) -> None:
    """插入或更新 cde_trials_change_logs 记录

    根据 registration_number、source_date 和 compare_date 进行 upsert 操作。

    Args:
        db: SQLite 客户端对象
        row: 变更日志字典，须含 registration_number、source_date、compare_date、
            source_file_path、compare_file_path
    """
    registration_number = row.get("registration_number")
    source_date = row.get("source_date")
    compare_date = row.get("compare_date")
    source_file_path = row.get("source_file_path")
    compare_file_path = row.get("compare_file_path")

    if not registration_number or not source_date or not compare_date or not source_file_path or not compare_file_path:
        raise ValueError(
            "registration_number、source_date、compare_date、source_file_path 和 compare_file_path 不能为空"
        )

    # 构建字段列表和值列表
    fields = [
        "registration_number",
        "source_date",
        "compare_date",
        "source_file_path",
        "compare_file_path",
        "related_registration_number_old",
        "related_registration_number_new",
        "former_name_old",
        "former_name_new",
        "popular_title_old",
        "popular_title_new",
        "trial_protocol_dup_reason_old",
        "trial_protocol_dup_reason_new",
        "latest_protocol_version_old",
        "latest_protocol_version_new",
        "version_date_old",
        "version_date_new",
        "contact_name_old",
        "contact_name_new",
        "contact_landline_old",
        "contact_landline_new",
        "contact_mobile_old",
        "contact_mobile_new",
        "contact_email_old",
        "contact_email_new",
        "contact_address_old",
        "contact_address_new",
        "contact_zip_code_old",
        "contact_zip_code_new",
        "funding_source_old",
        "funding_source_new",
        "inclusion_criteria_old",
        "inclusion_criteria_new",
        "exclusion_criteria_old",
        "exclusion_criteria_new",
        "insurance_for_subjects_old",
        "insurance_for_subjects_new",
        "principal_investigator_info_old",
        "principal_investigator_info_new",
        "participating_institutions_info_old",
        "participating_institutions_info_new",
        "trial_status_old",
        "trial_status_new",
        "current_enrollment_domestic_old",
        "current_enrollment_domestic_new",
        "current_enrollment_foreign_old",
        "current_enrollment_foreign_new",
    ]

    # 构建 INSERT 语句
    placeholders = ", ".join(["?" for _ in fields])
    values = [row.get(field) for field in fields]

    # 构建 UPDATE SET 子句（更新除唯一键外的所有字段，使用 excluded 引用 INSERT 的值）
    # 唯一键字段：registration_number, source_date, compare_date（索引 0, 1, 2）
    update_fields = fields[3:]  # 跳过前3个唯一键字段
    set_clause = ", ".join([f"{field} = excluded.{field}" for field in update_fields])

    # 使用 ON CONFLICT 进行 upsert 操作
    sql = f"""
    INSERT INTO cde_trials_change_logs ({", ".join(fields)})
    VALUES ({placeholders})
    ON CONFLICT (registration_number, source_date, compare_date)
    DO UPDATE SET {set_clause}
    """
    db.execute(sql, values)
    db.commit()
