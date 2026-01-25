"""CTR 数据库初始化与表结构创建。"""

import sqlite3
from pathlib import Path

from common.sqlite import DatabaseConfig, SQLiteClient


def _create_ctr_trials_table(db: SQLiteClient) -> None:
    """创建 ctr_trials 表（如果不存在）。"""
    sql = """
    CREATE TABLE IF NOT EXISTS ctr_trials (
        registration_number TEXT PRIMARY KEY,
        research_title TEXT,
        institution TEXT,
        id TEXT,
        research_type TEXT,
        registration_time DATE,
        is_download INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """
    db.execute_and_commit(sql)


def _create_ctr_trials_details_table(db: SQLiteClient) -> None:
    """创建 ctr_trials_details 表（如果不存在）。"""
    sql = """
    CREATE TABLE IF NOT EXISTS ctr_trials_details (
        registration_number TEXT PRIMARY KEY,
        last_refreshed_date TEXT,
        registration_date TEXT,
        registration_status TEXT,
        registration_status_en TEXT,
        public_title TEXT,
        public_title_en TEXT,
        english_acronym TEXT,
        english_acronym_en TEXT,
        scientific_title TEXT,
        scientific_title_en TEXT,
        study_subject_id TEXT,
        applicant TEXT,
        applicant_en TEXT,
        study_leader TEXT,
        study_leader_en TEXT,
        applicant_phone TEXT,
        study_leader_phone TEXT,
        applicant_fax TEXT,
        study_leader_fax TEXT,
        applicant_email TEXT,
        study_leader_email TEXT,
        applicant_website TEXT,
        study_leader_website TEXT,
        applicant_address TEXT,
        applicant_address_en TEXT,
        study_leader_address TEXT,
        study_leader_address_en TEXT,
        applicant_postcode TEXT,
        study_leader_postcode TEXT,
        applicant_institution TEXT,
        applicant_institution_en TEXT,
        leader_affiliation TEXT,
        leader_affiliation_en TEXT,
        ethic_committee_approved TEXT,
        ethic_committee_approved_en TEXT,
        ethic_committee_no TEXT,
        ethic_committee_file TEXT,
        ethic_committee_name TEXT,
        ethic_committee_name_en TEXT,
        ethic_committee_approval_date TEXT,
        ethic_committee_contact_name TEXT,
        ethic_committee_contact_name_en TEXT,
        ethic_committee_contact_address TEXT,
        ethic_committee_contact_address_en TEXT,
        ethic_committee_contact_phone TEXT,
        ethic_committee_contact_email TEXT,
        primary_sponsor TEXT,
        primary_sponsor_en TEXT,
        primary_sponsor_address TEXT,
        primary_sponsor_address_en TEXT,
        secondary_sponsor TEXT,
        funding_source TEXT,
        funding_source_en TEXT,
        target_disease TEXT,
        target_disease_en TEXT,
        target_disease_code TEXT,
        target_disease_code_en TEXT,
        study_type TEXT,
        study_type_en TEXT,
        study_phase TEXT,
        study_phase_en TEXT,
        study_design TEXT,
        study_design_en TEXT,
        study_objectives TEXT,
        study_objectives_en TEXT,
        treatment_description TEXT,
        treatment_description_en TEXT,
        inclusion_criteria TEXT,
        inclusion_criteria_en TEXT,
        exclusion_criteria TEXT,
        exclusion_criteria_en TEXT,
        study_execution_start_time TEXT,
        study_execution_end_time TEXT,
        recruiting_start_time TEXT,
        recruiting_end_time TEXT,
        interventions TEXT,
        recruitment_locations TEXT,
        outcomes TEXT,
        sample_collection TEXT,
        recruiting_status TEXT,
        recruiting_status_en TEXT,
        participant_age TEXT,
        gender TEXT,
        randomization_method TEXT,
        randomization_method_en TEXT,
        result_publication TEXT,
        blinding TEXT,
        blinding_en TEXT,
        final_results TEXT,
        final_results_en TEXT,
        ipd_sharing TEXT,
        ipd_sharing_method TEXT,
        ipd_sharing_method_en TEXT,
        data_management TEXT,
        data_management_en TEXT,
        safety_committee TEXT,
        safety_committee_en TEXT,
        is_parsed INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (registration_number) REFERENCES ctr_trials(registration_number)
    )
    """
    db.execute_and_commit(sql)
    try:
        db.execute_and_commit(
            "ALTER TABLE ctr_trials_details ADD COLUMN is_parsed INTEGER DEFAULT 0"
        )
    except sqlite3.OperationalError:
        pass


def initialize_database_and_table(
    logger,
    database_path: Path,
    create_if_not_exists: bool = True,
    use_wal_mode: bool = True,
    busy_timeout_ms: int = 30000,
) -> str:
    """初始化数据库和表结构（ctr_trials、ctr_trials_details）。

    Args:
        logger: 日志对象
        database_path: 数据库文件路径
        create_if_not_exists: 如果数据库不存在是否创建
        use_wal_mode: 是否启用 WAL 模式
        busy_timeout_ms: 数据库锁定等待超时（毫秒）

    Returns:
        数据库路径字符串

    Raises:
        RuntimeError: 数据库初始化失败
    """
    database_path_str = str(database_path)
    database_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        config = DatabaseConfig(
            use_wal_mode=use_wal_mode,
            create_if_not_exists=create_if_not_exists,
            busy_timeout_ms=busy_timeout_ms,
        )
        db = SQLiteClient(database_path_str, config)
        logger.info("  数据库连接初始化完成")

        _create_ctr_trials_table(db)
        _create_ctr_trials_details_table(db)
        logger.info("  数据库表结构初始化完成")
        db.close()
    except (sqlite3.OperationalError, sqlite3.DatabaseError, OSError) as e:
        msg = f"数据库初始化失败: {e}"
        logger.error("  %s", msg)
        raise RuntimeError(msg) from e

    return database_path_str
