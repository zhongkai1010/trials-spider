"""CDE 数据存储工具函数

提供数据库操作相关的工具函数。
"""

import logging
import time
from pathlib import Path
from typing import Dict, List, Tuple

from common.sqlite import SQLiteClient

logger = logging.getLogger(__name__)

# 定义数据表字段列表（排除 registration_number, created_at, updated_at）
# registration_number 是主键，created_at 和 updated_at 由系统自动管理
_DATA_FIELDS: List[str] = [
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
    "target_enrollment_domestic",
    "target_enrollment_foreign",
    "current_enrollment_domestic",
    "current_enrollment_foreign",
    "total_actual_enrollment_domestic",
    "total_actual_enrollment_foreign",
    "first_consent_date_domestic",
    "first_consent_date_foreign",
    "first_enrollment_date_domestic",
    "first_enrollment_date_foreign",
    "completion_date_domestic",
    "completion_date_foreign",
    "clinical_trial_results_summary",
]


def create_database_connection(
    database_path: str,
    use_wal_mode: bool = True,
) -> SQLiteClient:
    """创建并配置数据库连接

    Args:
        database_path: 数据库文件路径（字符串）
        use_wal_mode: 是否启用 WAL 模式

    Returns:
        SQLiteClient: 配置好的数据库客户端对象
    """
    # 步骤1: 创建数据库连接
    db = SQLiteClient(database_path)

    # 步骤2: 设置 busy_timeout 为 30000 毫秒（30秒）以处理并发锁定
    db.conn.execute("PRAGMA busy_timeout = 30000")

    # 步骤3: 如果配置了 WAL 模式，启用它（提高并发性能）
    if use_wal_mode:
        db.execute_and_commit("PRAGMA journal_mode=WAL")

    return db


def initialize_database(
    database_path: Path,
    create_if_not_exists: bool = True,
    use_wal_mode: bool = True,
) -> bool:
    """初始化数据库（检查文件、创建连接、创建表结构）

    Args:
        database_path: 数据库文件路径
        create_if_not_exists: 如果数据库不存在是否创建
        use_wal_mode: 是否启用 WAL 模式

    Returns:
        bool: 是否初始化成功
    """
    database_path_str = str(database_path)

    # 步骤1: 检查数据库是否存在，如果不存在则创建（如果配置允许）
    db_exists = database_path.exists()
    if not db_exists:
        if create_if_not_exists:
            logger.info(f"数据库文件不存在，正在创建: {database_path_str}")
            # 确保数据库文件的父目录存在
            database_path.parent.mkdir(parents=True, exist_ok=True)
        else:
            logger.error(f"数据库文件不存在: {database_path_str}")
            return False
    else:
        logger.info(f"数据库文件已存在: {database_path_str}")

    # 步骤2: 创建数据库连接并初始化表结构（如果不存在）
    try:
        # 使用统一的数据库连接创建函数
        db = create_database_connection(database_path_str, use_wal_mode)

        # 创建表（如果不存在）
        create_clinical_trials_table(db)
        db.close()
        logger.info("数据库初始化完成")
        return True
    except Exception as e:
        logger.error(f"数据库初始化失败: {e}")
        return False


def create_clinical_trials_table(db: SQLiteClient) -> None:
    """创建 clinical_trials 数据表（如果不存在）

    Args:
        db: SQLite 客户端对象
    """
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS clinical_trials (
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
        target_enrollment_domestic INTEGER,
        target_enrollment_foreign INTEGER,
        current_enrollment_domestic INTEGER,
        current_enrollment_foreign INTEGER,
        total_actual_enrollment_domestic INTEGER,
        total_actual_enrollment_foreign INTEGER,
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


def clinical_trials_exists(db: SQLiteClient, registration_number: str) -> bool:
    """检查 clinical_trials 表中数据是否存在（根据 registration_number）

    Args:
        db: SQLite 客户端对象
        registration_number: 注册号

    Returns:
        bool: 如果数据存在返回 True，否则返回 False
    """
    query_sql = "SELECT 1 FROM clinical_trials WHERE registration_number = ? LIMIT 1"
    result = db.execute(query_sql, (registration_number,))
    return result.fetchone() is not None


def _get_field_params(data: Dict) -> Tuple:
    """获取字段参数值元组

    Args:
        data: 数据字典

    Returns:
        Tuple: 字段参数值元组
    """
    params = []
    for field in _DATA_FIELDS:
        value = data.get(field)
        # 整数字段（target_enrollment_*, current_enrollment_*, total_actual_enrollment_*）
        if field in (
            "target_enrollment_domestic",
            "target_enrollment_foreign",
            "current_enrollment_domestic",
            "current_enrollment_foreign",
            "total_actual_enrollment_domestic",
            "total_actual_enrollment_foreign",
        ):
            params.append(value)
        else:
            params.append(value or "")
    return tuple(params)


def insert_or_replace_clinical_trials_data(db: SQLiteClient, data: Dict) -> None:
    """插入或替换 clinical_trials 表数据（根据 registration_number 判断是否存在，存在则更新，不存在则插入）
    带重试机制以处理数据库锁定错误

    Args:
        db: SQLite 客户端对象
        data: 数据字典
    """
    registration_number = data.get("registration_number") or ""

    # 获取字段参数
    field_params = _get_field_params(data)

    # 重试机制：最多重试 3 次
    max_retries = 3
    retry_delay = 0.1  # 初始延迟 100ms

    for attempt in range(max_retries):
        try:
            exists = clinical_trials_exists(db, registration_number)

            if exists:
                # 更新数据：更新所有字段并设置 updated_at
                set_clause = ", ".join([f"{field} = ?" for field in _DATA_FIELDS])
                update_sql = f"""
                UPDATE clinical_trials SET
                    {set_clause},
                    updated_at = CURRENT_TIMESTAMP
                WHERE registration_number = ?
                """
                params = field_params + (registration_number,)
                db.execute_and_commit(update_sql, params)
            else:
                # 插入新数据：包含 registration_number, 所有字段, created_at 和 updated_at 由数据库自动设置
                columns_insert = ", ".join(
                    ["registration_number"]
                    + _DATA_FIELDS
                    + ["created_at", "updated_at"]
                )
                placeholders_insert = (
                    ", ".join(["?"] * (len(_DATA_FIELDS) + 1))
                    + ", CURRENT_TIMESTAMP, CURRENT_TIMESTAMP"
                )
                insert_sql = f"""
                INSERT INTO clinical_trials ({columns_insert})
                VALUES ({placeholders_insert})
                """
                params = (registration_number,) + field_params
                db.execute_and_commit(insert_sql, params)

            # 成功执行，退出重试循环
            return

        except Exception as e:
            error_msg = str(e).lower()
            # 如果是数据库锁定错误且还有重试次数
            if (
                "locked" in error_msg or "database is locked" in error_msg
            ) and attempt < max_retries - 1:
                # 指数退避：延迟时间逐渐增加
                time.sleep(retry_delay * (2**attempt))
                continue
            else:
                # 其他错误或重试次数用尽，直接抛出异常
                raise
