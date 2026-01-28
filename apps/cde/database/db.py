"""CDE 数据库基础：重试、初始化及建表。

注意：本模块不使用外键约束，所有表之间通过业务逻辑维护数据一致性。
"""

import logging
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


def create_cde_trials_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cde_trials 数据表（如果不存在）

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cde_trials"

    # 检查表是否已存在
    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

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
        is_parsed INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """
    table_created = db.initialize_table(create_table_sql, table_name, if_not_exists=True)

    # 记录表创建结果
    if table_created:
        logger.info("  表 %s 创建成功", table_name)
    else:
        logger.info("  表 %s 已存在，跳过创建", table_name)

    # 验证表是否存在
    table_exists_after = db.table_exists(table_name)
    if table_exists_after:
        logger.info("  表 %s 验证成功，已存在", table_name)
    else:
        logger.error("  表 %s 验证失败，表不存在", table_name)


def create_cde_trials_change_logs_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cde_trials_change_logs 数据表（如果不存在）

    用于存储试验数据变更记录。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cde_trials_change_logs"

    # 检查表是否已存在
    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cde_trials_change_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        registration_number TEXT NOT NULL,
        source_date TEXT NOT NULL,
        compare_date TEXT NOT NULL,
        source_file_path TEXT NOT NULL,
        compare_file_path TEXT NOT NULL,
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
    table_created = db.initialize_table(create_table_sql, table_name, if_not_exists=True)

    # 记录表创建结果
    if table_created:
        logger.info("  表 %s 创建成功", table_name)
    else:
        logger.info("  表 %s 已存在，跳过创建", table_name)

    # 创建唯一索引（如果不存在），用于 ON CONFLICT 操作
    create_unique_index_sql = """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_cde_trials_change_logs_unique
    ON cde_trials_change_logs (registration_number, source_date, compare_date)
    """
    try:
        db.execute(create_unique_index_sql)
        db.commit()
    except Exception as e:
        # 如果索引已存在或其他错误，记录但不中断
        logger.debug("  创建唯一索引时出现异常（可能已存在）: %s", e)

    # 验证表是否存在
    table_exists_after = db.table_exists(table_name)
    if table_exists_after:
        logger.info("  表 %s 验证成功，已存在", table_name)
    else:
        logger.error("  表 %s 验证失败，表不存在", table_name)


def create_cde_trials_deletion_logs_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cde_trials_deletion_logs 数据表（如果不存在）

    用于存储试验注销记录。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cde_trials_deletion_logs"

    # 检查表是否已存在
    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cde_trials_deletion_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        registration_number TEXT NOT NULL,
        collect_time TEXT NOT NULL,
        created_at TEXT DEFAULT (datetime('now','localtime'))
    )
    """
    table_created = db.initialize_table(create_table_sql, table_name, if_not_exists=True)

    # 记录表创建结果
    if table_created:
        logger.info("  表 %s 创建成功", table_name)
    else:
        logger.info("  表 %s 已存在，跳过创建", table_name)

    # 验证表是否存在
    table_exists_after = db.table_exists(table_name)
    if table_exists_after:
        logger.info("  表 %s 验证成功，已存在", table_name)
    else:
        logger.error("  表 %s 验证失败，表不存在", table_name)


def create_cde_trials_institutions_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cde_trials_institutions 数据表（如果不存在）

    用于存储参与机构的明细数据。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cde_trials_institutions"

    # 检查表是否已存在
    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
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
    table_created = db.initialize_table(create_table_sql, table_name, if_not_exists=True)

    # 记录表创建结果
    if table_created:
        logger.info("  表 %s 创建成功", table_name)
    else:
        logger.info("  表 %s 已存在，跳过创建", table_name)

    # 验证表是否存在
    table_exists_after = db.table_exists(table_name)
    if table_exists_after:
        logger.info("  表 %s 验证成功，已存在", table_name)
    else:
        logger.error("  表 %s 验证失败，表不存在", table_name)


def create_cde_trials_investigators_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cde_trials_investigators 数据表（如果不存在）

    用于存储研究者的明细数据。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cde_trials_investigators"

    # 检查表是否已存在
    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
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
    table_created = db.initialize_table(create_table_sql, table_name, if_not_exists=True)

    # 记录表创建结果
    if table_created:
        logger.info("  表 %s 创建成功", table_name)
    else:
        logger.info("  表 %s 已存在，跳过创建", table_name)

    # 验证表是否存在
    table_exists_after = db.table_exists(table_name)
    if table_exists_after:
        logger.info("  表 %s 验证成功，已存在", table_name)
    else:
        logger.error("  表 %s 验证失败，表不存在", table_name)


def create_cde_trials_sponsors_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cde_trials_sponsors 数据表（如果不存在）

    用于存储申办方的明细数据。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cde_trials_sponsors"

    # 检查表是否已存在
    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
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
    table_created = db.initialize_table(create_table_sql, table_name, if_not_exists=True)

    # 记录表创建结果
    if table_created:
        logger.info("  表 %s 创建成功", table_name)
    else:
        logger.info("  表 %s 已存在，跳过创建", table_name)

    # 验证表是否存在
    table_exists_after = db.table_exists(table_name)
    if table_exists_after:
        logger.info("  表 %s 验证成功，已存在", table_name)
    else:
        logger.error("  表 %s 验证失败，表不存在", table_name)


def create_cde_trials_indexes(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 CDE 相关表的索引

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    logger.info("  开始创建索引")

    # cde_trials_institutions 表的索引
    index_institutions_registration_number_sql = """
    CREATE INDEX IF NOT EXISTS idx_cde_trials_institutions_registration_number 
    ON cde_trials_institutions(registration_number)
    """
    db.execute_and_commit(index_institutions_registration_number_sql)
    logger.info("  索引 idx_cde_trials_institutions_registration_number 创建成功")

    index_institutions_institution_name_sql = """
    CREATE INDEX IF NOT EXISTS idx_cde_trials_institutions_institution_name 
    ON cde_trials_institutions(institution_name)
    """
    db.execute_and_commit(index_institutions_institution_name_sql)
    logger.info("  索引 idx_cde_trials_institutions_institution_name 创建成功")

    # cde_trials_investigators 表的索引
    index_investigators_registration_number_sql = """
    CREATE INDEX IF NOT EXISTS idx_cde_trials_investigators_registration_number 
    ON cde_trials_investigators(registration_number)
    """
    db.execute_and_commit(index_investigators_registration_number_sql)
    logger.info("  索引 idx_cde_trials_investigators_registration_number 创建成功")

    index_investigators_institution_name_sql = """
    CREATE INDEX IF NOT EXISTS idx_cde_trials_investigators_institution_name 
    ON cde_trials_investigators(institution_name)
    """
    db.execute_and_commit(index_investigators_institution_name_sql)
    logger.info("  索引 idx_cde_trials_investigators_institution_name 创建成功")

    index_investigators_name_sql = """
    CREATE INDEX IF NOT EXISTS idx_cde_trials_investigators_name 
    ON cde_trials_investigators(name)
    """
    db.execute_and_commit(index_investigators_name_sql)
    logger.info("  索引 idx_cde_trials_investigators_name 创建成功")

    # cde_trials_sponsors 表的索引
    index_sponsors_registration_number_sql = """
    CREATE INDEX IF NOT EXISTS idx_cde_trials_sponsors_registration_number 
    ON cde_trials_sponsors(registration_number)
    """
    db.execute_and_commit(index_sponsors_registration_number_sql)
    logger.info("  索引 idx_cde_trials_sponsors_registration_number 创建成功")

    index_sponsors_institution_name_sql = """
    CREATE INDEX IF NOT EXISTS idx_cde_trials_sponsors_institution_name 
    ON cde_trials_sponsors(institution_name)
    """
    db.execute_and_commit(index_sponsors_institution_name_sql)
    logger.info("  索引 idx_cde_trials_sponsors_institution_name 创建成功")

    logger.info("  索引创建完成")


def initialize_database_and_table(
    logger: logging.Logger,
    database_path: Path,
    create_if_not_exists: bool = True,
    use_wal_mode: bool = True,
    busy_timeout_ms: int = 30000,
) -> str:
    """初始化数据库和表结构

    Args:
        logger: 日志对象
        database_path: 数据库文件路径
        create_if_not_exists: 如果数据库不存在是否创建
        use_wal_mode: 是否启用 WAL 模式
        busy_timeout_ms: 数据库锁定等待超时（毫秒）

    Returns:
        str: 数据库路径字符串

    Raises:
        RuntimeError: 如果数据库初始化失败
    """
    database_path_str = str(database_path)

    # 确保数据库文件的父目录存在
    database_path.parent.mkdir(parents=True, exist_ok=True)

    # 检查数据库文件是否已存在
    database_file_exists = database_path.exists()
    if database_file_exists:
        logger.info("  数据库文件已存在: %s", database_path_str)
    else:
        logger.info("  数据库文件不存在，将创建: %s", database_path_str)

    # 创建数据库连接并初始化表结构（如果不存在）
    try:
        config = DatabaseConfig(
            use_wal_mode=use_wal_mode,
            create_if_not_exists=create_if_not_exists,
            busy_timeout_ms=busy_timeout_ms,
        )
        db = SQLiteClient(database_path_str, config)
        logger.info("  数据库连接初始化成功")

        # 记录 WAL 模式状态
        if use_wal_mode:
            logger.info("  WAL 模式已启用")
        else:
            logger.info("  WAL 模式未启用")

        # 创建表（如果不存在）
        logger.info("  开始初始化数据库表结构")
        create_cde_trials_table(db, logger)
        create_cde_trials_change_logs_table(db, logger)
        create_cde_trials_deletion_logs_table(db, logger)
        create_cde_trials_institutions_table(db, logger)
        create_cde_trials_investigators_table(db, logger)
        create_cde_trials_sponsors_table(db, logger)

        # 创建索引
        create_cde_trials_indexes(db, logger)

        logger.info("  数据库表结构初始化完成")

        db.close()
        logger.info("  数据库连接已关闭")
    except (OSError, ValueError) as e:
        error_msg = f"数据库初始化失败: {e}"
        logger.error(error_msg)
        raise RuntimeError(error_msg) from e

    return database_path_str
