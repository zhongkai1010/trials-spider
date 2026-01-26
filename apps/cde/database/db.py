"""CDE 数据库基础：重试、初始化及建表。"""

import logging
import re
import threading
import time
from pathlib import Path
from typing import Callable, TypeVar

from constants import CDE_DB_MAX_RETRIES, CDE_DB_RETRY_DELAY

from common.sqlite import DatabaseConfig, SQLiteClient

T = TypeVar("T")

# 多线程写 SQLite 时串行化写操作，避免 database is locked
_db_write_lock = threading.Lock()


def retry_on_database_lock(
    operation: Callable[[], T], operation_name: str = "数据库操作"
) -> T:
    """数据库锁定错误时重试；写操作在进程内串行化以降低 SQLite 锁冲突。"""
    last_exception: Exception | None = None
    for attempt in range(CDE_DB_MAX_RETRIES):
        try:
            with _db_write_lock:
                return operation()
        except Exception as e:
            last_exception = e
            msg = str(e).lower()
            is_lock_error = "locked" in msg or "database is locked" in msg or "busy" in msg
            if is_lock_error and attempt < CDE_DB_MAX_RETRIES - 1:
                time.sleep(CDE_DB_RETRY_DELAY * (2**attempt))
                continue
            raise
    if last_exception is not None:
        raise last_exception
    raise RuntimeError(f"{operation_name}失败：未知错误")


def _migrate_cde_trials_institutions_add_unique_if_missing(
    db: SQLiteClient,
    logger: logging.Logger,
    cde_trials_institutions_sql: str,
) -> None:
    """若 cde_trials_institutions 缺少 UNIQUE(registration_number, institution_name)，则重建表并补上约束。"""
    db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='cde_trials_institutions'"
    )
    row = db.fetchone()
    if not row or not row[0]:
        return
    ddl = str(row[0])
    if re.search(
        r"UNIQUE\s*\(\s*registration_number\s*,\s*institution_name\s*\)",
        ddl,
        re.IGNORECASE,
    ):
        return  # 已有约束，无需迁移
    logger.info(
        "cde_trials_institutions 缺少 UNIQUE(registration_number, institution_name)，执行表结构迁移"
    )
    db.execute_and_commit("DROP TABLE IF EXISTS cde_trials_institutions_new")
    new_table_sql = cde_trials_institutions_sql.replace(
        "CREATE TABLE IF NOT EXISTS cde_trials_institutions (",
        "CREATE TABLE cde_trials_institutions_new (",
    )
    db.execute_and_commit(new_table_sql)
    db.execute_and_commit("""
        INSERT INTO cde_trials_institutions_new (
            registration_number, institution_name, country_or_region, province, city, postal_address, is_lead_unit, created_at, updated_at
        )
        SELECT
            registration_number, institution_name,
            MAX(country_or_region), MAX(province), MAX(city), MAX(postal_address),
            MAX(COALESCE(is_lead_unit, 0)),
            MIN(created_at), MAX(updated_at)
        FROM cde_trials_institutions
        GROUP BY registration_number, institution_name
    """)
    db.execute_and_commit("DROP TABLE cde_trials_institutions")
    db.execute_and_commit(
        "ALTER TABLE cde_trials_institutions_new RENAME TO cde_trials_institutions"
    )
    logger.info("cde_trials_institutions 表结构迁移完成")


def initialize_database_and_table(
    logger: logging.Logger,
    database_path: Path,
    create_if_not_exists: bool = True,
    use_wal_mode: bool = True,
    busy_timeout_ms: int = 30000,
) -> str:
    """初始化数据库与 cde_trials、cde_trials_change_logs、cde_trials_deletion_logs、cde_trials_institutions、cde_trials_investigators、cde_trials_sponsors 表，返回数据库路径字符串。"""
    path_str = str(database_path)
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=create_if_not_exists,
        busy_timeout_ms=busy_timeout_ms,
    )
    db = SQLiteClient(path_str, config)
    try:
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS cde_trials (
            registration_number TEXT PRIMARY KEY,
            first_public_info_date TEXT,
            related_registration_number TEXT,
            drug_name TEXT,
            former_name TEXT,
            drug_type TEXT,
            acceptance_number TEXT,
            indication TEXT,
            professional_title TEXT,
            popular_title TEXT,
            trial_protocol_number TEXT,
            latest_protocol_version TEXT,
            version_date TEXT,
            combined_medication TEXT,
            applicant_name TEXT,
            contact_name TEXT,
            contact_landline TEXT,
            contact_mobile TEXT,
            contact_email TEXT,
            contact_address TEXT,
            contact_zip_code TEXT,
            trial_purpose TEXT,
            trial_classification TEXT,
            trial_phase TEXT,
            design_type TEXT,
            randomization TEXT,
            blinding TEXT,
            trial_scope TEXT,
            age TEXT,
            gender TEXT,
            healthy_volunteers TEXT,
            inclusion_criteria TEXT,
            exclusion_criteria TEXT,
            test_drug TEXT,
            control_drug TEXT,
            primary_endpoints TEXT,
            secondary_endpoints TEXT,
            data_monitoring_committee TEXT,
            insurance_for_subjects TEXT,
            principal_investigator_info TEXT,
            participating_institutions_info TEXT,
            ethics_committee_info TEXT,
            trial_status TEXT,
            trial_status_desc TEXT,
            target_enrollment_domestic INTEGER,
            target_enrollment_foreign INTEGER,
            current_enrollment_domestic INTEGER,
            current_enrollment_foreign INTEGER,
            total_actual_enrollment_domestic INTEGER,
            total_actual_enrollment_foreign INTEGER,
            target_enrollment TEXT,
            current_enrollment TEXT,
            total_actual_enrollment TEXT,
            first_consent_date_domestic TEXT,
            first_consent_date_foreign TEXT,
            first_enrollment_date_domestic TEXT,
            first_enrollment_date_foreign TEXT,
            completion_date_domestic TEXT,
            completion_date_foreign TEXT,
            clinical_trial_results_summary TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
        db.execute_and_commit(create_table_sql)
        changelog_sql = """
        CREATE TABLE IF NOT EXISTS cde_trials_change_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registration_number TEXT NOT NULL,
            collect_date TEXT NOT NULL,
            related_registration_number_old TEXT,
            related_registration_number_new TEXT,
            former_name_old TEXT,
            former_name_new TEXT,
            popular_title_old TEXT,
            popular_title_new TEXT,
            trial_protocol_dup_reason_old TEXT,
            trial_protocol_dup_reason_new TEXT,
            latest_protocol_version_old TEXT,
            latest_protocol_version_new TEXT,
            version_date_old TEXT,
            version_date_new TEXT,
            contact_name_old TEXT,
            contact_name_new TEXT,
            contact_landline_old TEXT,
            contact_landline_new TEXT,
            contact_mobile_old TEXT,
            contact_mobile_new TEXT,
            contact_email_old TEXT,
            contact_email_new TEXT,
            contact_address_old TEXT,
            contact_address_new TEXT,
            contact_zip_code_old TEXT,
            contact_zip_code_new TEXT,
            funding_source_old TEXT,
            funding_source_new TEXT,
            inclusion_criteria_old TEXT,
            inclusion_criteria_new TEXT,
            exclusion_criteria_old TEXT,
            exclusion_criteria_new TEXT,
            insurance_for_subjects_old TEXT,
            insurance_for_subjects_new TEXT,
            principal_investigator_info_old TEXT,
            principal_investigator_info_new TEXT,
            participating_institutions_info_old TEXT,
            participating_institutions_info_new TEXT,
            trial_status_old TEXT,
            trial_status_new TEXT,
            current_enrollment_domestic_old INTEGER,
            current_enrollment_domestic_new INTEGER,
            current_enrollment_foreign_old INTEGER,
            current_enrollment_foreign_new INTEGER,
            created_at TEXT DEFAULT (datetime('now','localtime'))
        )
        """
        db.execute_and_commit(changelog_sql)
        deletion_log_sql = """
        CREATE TABLE IF NOT EXISTS cde_trials_deletion_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registration_number TEXT NOT NULL,
            collect_time TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now','localtime'))
        )
        """
        db.execute_and_commit(deletion_log_sql)
        cde_trials_institutions_sql = """
        CREATE TABLE IF NOT EXISTS cde_trials_institutions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registration_number TEXT NOT NULL,
            institution_name TEXT,
            country_or_region TEXT,
            province TEXT,
            city TEXT,
            postal_address TEXT,
            is_lead_unit INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(registration_number, institution_name)
        )
        """
        db.execute_and_commit(cde_trials_institutions_sql)
        # 迁移：若 cde_trials_institutions 缺少 UNIQUE(registration_number, institution_name)，
        # 则重建表并补上约束（旧库可能在该约束加入前已建表，CREATE TABLE IF NOT EXISTS 不会改已有表）
        _migrate_cde_trials_institutions_add_unique_if_missing(db, logger, cde_trials_institutions_sql)
        cde_trials_investigators_sql = """
        CREATE TABLE IF NOT EXISTS cde_trials_investigators (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registration_number TEXT NOT NULL,
            institution_name TEXT NOT NULL,
            name TEXT,
            degree TEXT,
            professional_title TEXT,
            phone TEXT,
            email TEXT,
            postal_address TEXT,
            postal_code TEXT,
            country_or_region TEXT,
            province TEXT,
            city TEXT,
            is_principal_investigator INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(registration_number, institution_name, name)
        )
        """
        db.execute_and_commit(cde_trials_investigators_sql)
        cde_trials_sponsors_sql = """
        CREATE TABLE IF NOT EXISTS cde_trials_sponsors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registration_number TEXT NOT NULL,
            institution_name TEXT NOT NULL,
            contact_name TEXT,
            contact_landline TEXT,
            contact_mobile TEXT,
            contact_email TEXT,
            contact_postal_address TEXT,
            contact_postal_code TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(registration_number, institution_name)
        )
        """
        db.execute_and_commit(cde_trials_sponsors_sql)
        
        # 创建索引
        # cde_trials_institutions 表的索引
        index_institutions_registration_number_sql = """
        CREATE INDEX IF NOT EXISTS idx_cde_trials_institutions_registration_number 
        ON cde_trials_institutions(registration_number)
        """
        db.execute_and_commit(index_institutions_registration_number_sql)
        
        index_institutions_institution_name_sql = """
        CREATE INDEX IF NOT EXISTS idx_cde_trials_institutions_institution_name 
        ON cde_trials_institutions(institution_name)
        """
        db.execute_and_commit(index_institutions_institution_name_sql)
        
        # cde_trials_investigators 表的索引
        index_investigators_registration_number_sql = """
        CREATE INDEX IF NOT EXISTS idx_cde_trials_investigators_registration_number 
        ON cde_trials_investigators(registration_number)
        """
        db.execute_and_commit(index_investigators_registration_number_sql)
        
        index_investigators_institution_name_sql = """
        CREATE INDEX IF NOT EXISTS idx_cde_trials_investigators_institution_name 
        ON cde_trials_investigators(institution_name)
        """
        db.execute_and_commit(index_investigators_institution_name_sql)
        
        index_investigators_name_sql = """
        CREATE INDEX IF NOT EXISTS idx_cde_trials_investigators_name 
        ON cde_trials_investigators(name)
        """
        db.execute_and_commit(index_investigators_name_sql)
        
        # cde_trials_sponsors 表的索引
        index_sponsors_registration_number_sql = """
        CREATE INDEX IF NOT EXISTS idx_cde_trials_sponsors_registration_number 
        ON cde_trials_sponsors(registration_number)
        """
        db.execute_and_commit(index_sponsors_registration_number_sql)
        
        index_sponsors_institution_name_sql = """
        CREATE INDEX IF NOT EXISTS idx_cde_trials_sponsors_institution_name 
        ON cde_trials_sponsors(institution_name)
        """
        db.execute_and_commit(index_sponsors_institution_name_sql)
        
        logger.info("数据库表结构初始化完成")
    finally:
        db.close()
    return path_str
