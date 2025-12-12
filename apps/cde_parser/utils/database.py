"""
数据库操作模块（apps 版）

封装 common.sqlite 中的数据库操作函数，供 apps/cde_parser 使用。
"""

import os
import sys
from pathlib import Path
import logging
from typing import Dict, List, Tuple, Callable, TypeVar
import time

# 将项目根目录加入 sys.path，便于导入 common 包
# 使用防重复插入机制，避免多次插入
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# ruff: noqa: E402

from common.sqlite import SQLiteClient, DatabaseConfig  # type: ignore

from utils.constants import DB_MAX_RETRIES, DB_RETRY_DELAY

T = TypeVar("T")


def _retry_on_database_lock(
    operation: Callable[[], T], operation_name: str = "数据库操作"
) -> T:
    """
    在数据库锁定错误时重试操作的装饰器函数。

    Args:
        operation: 要执行的操作函数（无参数）
        operation_name: 操作名称，用于错误消息

    Returns:
        操作函数的返回值

    Raises:
        原始异常（如果重试次数用尽或不是锁定错误）
    """
    last_exception: Exception | None = None
    for attempt in range(DB_MAX_RETRIES):
        try:
            return operation()
        except Exception as e:
            last_exception = e
            error_msg = str(e).lower()
            # 如果是数据库锁定错误且还有重试次数
            if (
                "locked" in error_msg or "database is locked" in error_msg
            ) and attempt < DB_MAX_RETRIES - 1:
                # 指数退避：延迟时间逐渐增加
                delay = DB_RETRY_DELAY * (2**attempt)
                time.sleep(delay)
                continue
            else:
                # 其他错误或重试次数用尽，直接抛出异常
                raise
    # 理论上不会到达这里，但为了类型检查需要
    if last_exception is not None:
        raise last_exception
    raise RuntimeError(f"{operation_name}失败：未知错误")


def initialize_database_and_table(
    logger: logging.Logger,
    database_path: Path,
    create_if_not_exists: bool = True,
    use_wal_mode: bool = True,
) -> str:
    """初始化数据库和表结构（统一封装函数）

    此函数封装了数据库初始化的完整流程：
    1. 创建数据库连接（如果不存在会自动创建）
    2. 创建数据表结构
    3. 关闭数据库连接

    Args:
        logger: 日志对象
        database_path: 数据库文件路径
        create_if_not_exists: 如果数据库不存在是否创建，默认为 True
        use_wal_mode: 是否启用 WAL 模式，默认为 True

    Returns:
        str: 数据库文件路径字符串

    Raises:
        FileNotFoundError: 如果数据库文件不存在且 create_if_not_exists=False
        OSError: 如果无法创建数据库文件
        sqlite3.Error: 如果数据库连接失败
    """
    # 使用 SQLiteClient 创建数据库连接
    # SQLiteClient 会自动处理文件创建
    database_path_str = str(database_path)
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode, create_if_not_exists=create_if_not_exists
    )
    db = SQLiteClient(database_path_str, config)
    try:
        # 使用 SQLiteClient 的 initialize_table 方法创建表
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
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            is_analyzed BOOLEAN NOT NULL DEFAULT 0
        )
        """
        db.initialize_table(create_table_sql, "cde_trials", if_not_exists=True)
        logger.info("数据库表结构初始化完成")
    finally:
        db.close()

    return database_path_str


def cde_trials_exists(db: SQLiteClient, registration_number: str) -> bool:
    """检查 cde_trials 表中数据是否存在（根据 registration_number）

    Args:
        db: SQLite 客户端对象
        registration_number: 注册号

    Returns:
        bool: 如果数据存在返回 True，否则返回 False
    """
    query_sql = "SELECT 1 FROM cde_trials WHERE registration_number = ? LIMIT 1"
    result = db.execute(query_sql, (registration_number,))
    return result.fetchone() is not None


def insert_or_replace_cde_trials_data(db: SQLiteClient, data: Dict) -> None:
    """插入或替换 cde_trials 表数据（根据 registration_number 判断是否存在，存在则更新，不存在则插入）
    带重试机制以处理数据库锁定错误

    Args:
        db: SQLite 客户端对象
        data: 数据字典
    """
    registration_number = data.get("registration_number") or ""

    # 获取字段参数
    field_params = _get_cde_field_params(data)

    def _insert_or_update_operation() -> None:
        """执行插入或更新操作的内部函数。"""
        exists = cde_trials_exists(db, registration_number)

        if exists:
            # 更新数据：更新所有字段，设置 updated_at，并将 is_analyzed 重置为 0
            set_clause = ", ".join([f"{field} = ?" for field in _CDE_DATA_FIELDS])
            update_sql = f"""
            UPDATE cde_trials SET
                {set_clause},
                updated_at = CURRENT_TIMESTAMP,
                is_analyzed = 0
            WHERE registration_number = ?
            """
            params = field_params + (registration_number,)
            db.execute_and_commit(update_sql, params)
        else:
            # 插入新数据：包含 registration_number, 所有字段, is_analyzed 显式设置为 0, created_at 和 updated_at 由数据库自动设置
            columns_insert = ", ".join(
                ["registration_number"]
                + _CDE_DATA_FIELDS
                + ["is_analyzed", "created_at", "updated_at"]
            )
            placeholders_insert = (
                ", ".join(["?"] * (len(_CDE_DATA_FIELDS) + 1))
                + ", 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP"
            )
            insert_sql = f"""
            INSERT INTO cde_trials ({columns_insert})
            VALUES ({placeholders_insert})
            """
            params = (registration_number,) + field_params
            db.execute_and_commit(insert_sql, params)

    # 使用重试机制执行操作
    _retry_on_database_lock(_insert_or_update_operation, "插入或更新数据")


def update_cde_trials_data(db: SQLiteClient, data: Dict) -> None:
    """根据 registration_number 更新 cde_trials 表数据
    带重试机制以处理数据库锁定错误

    Args:
        db: SQLite 客户端对象
        data: 数据字典，必须包含 registration_number

    Raises:
        ValueError: 如果 data 中缺少 registration_number
        RuntimeError: 如果记录不存在
    """
    registration_number = data.get("registration_number") or ""
    if not registration_number:
        raise ValueError("data 中必须包含 registration_number")

    # 获取字段参数
    field_params = _get_cde_field_params(data)

    def _update_operation() -> None:
        """执行更新操作的内部函数。"""
        # 检查记录是否存在
        exists = cde_trials_exists(db, registration_number)
        if not exists:
            raise RuntimeError(
                f"记录不存在，无法更新: registration_number = {registration_number}"
            )

        # 更新数据：更新所有字段，设置 updated_at，并将 is_analyzed 重置为 0
        set_clause = ", ".join([f"{field} = ?" for field in _CDE_DATA_FIELDS])
        update_sql = f"""
        UPDATE cde_trials SET
            {set_clause},
            updated_at = CURRENT_TIMESTAMP,
            is_analyzed = 0
        WHERE registration_number = ?
        """
        params = field_params + (registration_number,)
        db.execute_and_commit(update_sql, params)

    # 使用重试机制执行操作
    _retry_on_database_lock(_update_operation, "更新数据")


# CDE 数据表字段列表（排除 registration_number, created_at, updated_at）
# registration_number 是主键，created_at 和 updated_at 由系统自动管理
_CDE_DATA_FIELDS: List[str] = [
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


def _get_cde_field_params(data: Dict) -> Tuple:
    """获取 CDE 字段参数值元组

    Args:
        data: 数据字典

    Returns:
        Tuple: 字段参数值元组
    """
    params = []
    for field in _CDE_DATA_FIELDS:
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
