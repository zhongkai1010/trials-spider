"""
数据库操作模块（apps 版）

封装 CTR 解析相关的数据库操作函数，供 apps/ctr_parser 使用。
"""

import os
import sys
from datetime import datetime
from pathlib import Path
from typing import List

# TODO #1: sys.path重复插入 - 统一在入口文件处理，或使用相对导入
# 将项目根目录加入 sys.path，便于导入 common 包
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")))

from common.sqlite import SQLiteClient  # type: ignore

# CTR trials details 表字段列表（排除 registration_number, created_at, updated_at）
# registration_number 是主键，created_at 和 updated_at 由系统自动管理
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


def _get_current_timestamp() -> str:
    """获取当前时间戳（24小时制格式）

    Returns:
        str: 格式为 'YYYY-MM-DD HH:MM:SS' 的时间字符串（24小时制）
    """
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# TODO #16: 数据库连接未使用上下文管理器 - 使用上下文管理器确保资源释放
# TODO #5: 数据库连接复用不足 - 考虑连接池或优化批量操作大小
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

    # TODO #12: 数据库锁定处理 - 使用指数退避，增加最大重试次数配置
    # 步骤2: 设置 busy_timeout 为 30000 毫秒（30秒）以处理并发锁定
    db.conn.execute("PRAGMA busy_timeout = 30000")  # TODO #28: 魔法数字 - 提取为命名常量

    # 步骤3: 如果配置了 WAL 模式，启用它（提高并发性能）
    if use_wal_mode:
        db.execute_and_commit("PRAGMA journal_mode=WAL")

    return db


def initialize_database(
    database_path: str | Path,
    use_wal_mode: bool = True,
) -> SQLiteClient:
    """创建并初始化数据库连接（统一函数）

    Args:
        database_path: 数据库文件路径（字符串或 Path 对象）
        use_wal_mode: 是否启用 WAL 模式

    Returns:
        SQLiteClient: 配置好的数据库客户端对象
    """
    # 转换为字符串路径
    database_path_str = str(database_path)

    # 使用统一的数据库连接创建函数
    return create_database_connection(database_path_str, use_wal_mode)


def create_ctr_trials_details_table(db: SQLiteClient) -> None:
    """创建 ctr_trials_details 数据表（如果不存在）

    Args:
        db: SQLite 客户端对象
    """
    create_table_sql = """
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
    db.execute_and_commit(create_table_sql)

    # 如果表已存在但没有 is_parsed 字段，则添加该字段
    try:
        db.execute_and_commit(
            "ALTER TABLE ctr_trials_details ADD COLUMN is_parsed INTEGER DEFAULT 0"
        )
    except Exception:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型（OperationalError等）
        # 字段已存在或表不存在，忽略错误
        pass


def ctr_trials_details_exists(db: SQLiteClient, registration_number: str) -> bool:
    """检查 ctr_trials_details 表中数据是否存在（根据 registration_number）

    Args:
        db: SQLite 客户端对象
        registration_number: 注册号

    Returns:
        bool: 如果数据存在返回 True，否则返回 False
    """
    query_sql = "SELECT 1 FROM ctr_trials_details WHERE registration_number = ? LIMIT 1"
    result = db.execute(query_sql, (registration_number,))
    return result.fetchone() is not None


def insert_or_replace_ctr_trials_details(db: SQLiteClient, data: dict) -> bool:
    """插入或替换 ctr_trials_details 表数据（根据 registration_number 判断是否存在，存在则更新，不存在则插入）

    Args:
        db: SQLite 客户端对象
        data: 数据字典

    Returns:
        bool: True=插入新数据，False=更新已存在数据
    """
    registration_number = data.get("registration_number") or ""
    if not registration_number:
        raise ValueError("registration_number 不能为空")

    exists = ctr_trials_details_exists(db, registration_number)

    # 获取字段值（使用统一的字段列表常量）
    field_values = [data.get(field, "") or "" for field in _CTR_TRIALS_DETAILS_FIELDS]

    if exists:
        # 更新数据：更新所有字段，设置 is_parsed = 1 和 updated_at
        set_clause = ", ".join([f"{field} = ?" for field in _CTR_TRIALS_DETAILS_FIELDS])
        update_sql = f"""
        UPDATE ctr_trials_details SET
            {set_clause},
            is_parsed = 1,
            updated_at = CURRENT_TIMESTAMP
        WHERE registration_number = ?
        """
        params = tuple(field_values) + (registration_number,)
        db.execute_and_commit(update_sql, params)
        return False  # 返回 False 表示更新
    else:
        # 插入新数据：包含 is_parsed = 1（表示已解析）
        columns = ", ".join(
            ["registration_number"]
            + _CTR_TRIALS_DETAILS_FIELDS
            + ["is_parsed", "created_at", "updated_at"]
        )
        placeholders = (
            ", ".join(["?"] * (len(_CTR_TRIALS_DETAILS_FIELDS) + 1))
            + ", 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP"
        )
        insert_sql = f"""
        INSERT INTO ctr_trials_details ({columns})
        VALUES ({placeholders})
        """
        params = (registration_number,) + tuple(field_values)
        db.execute_and_commit(insert_sql, params)
        return True  # 返回 True 表示插入


def update_ctr_trials_details_is_parsed(
    db: SQLiteClient, registration_number: str, is_parsed: int = 1
) -> None:
    """更新 ctr_trials_details 表的 is_parsed 字段

    Args:
        db: SQLite 客户端对象
        registration_number: 注册号
        is_parsed: 是否已解析（1=已解析，0=未解析）
    """
    update_sql = (
        "UPDATE ctr_trials_details SET is_parsed = ? WHERE registration_number = ?"
    )
    db.execute_and_commit(update_sql, (is_parsed, registration_number))


def initialize_database_and_table(
    logger,
    database_path: Path,
    create_if_not_exists: bool = True,
    use_wal_mode: bool = True,
) -> str:
    """初始化数据库和表结构

    Args:
        logger: 日志对象
        database_path: 数据库文件路径
        create_if_not_exists: 如果数据库不存在是否创建
        use_wal_mode: 是否启用 WAL 模式

    Returns:
        str: 数据库路径字符串

    Raises:
        RuntimeError: 如果数据库初始化失败
    """
    database_path_str = str(database_path)

    # 确保数据库文件的父目录存在
    database_path.parent.mkdir(parents=True, exist_ok=True)

    # 创建数据库连接并初始化表结构（如果不存在）
    try:
        # 使用统一的数据库初始化函数（创建连接、设置 busy_timeout、启用 WAL 模式）
        db = create_database_connection(database_path_str, use_wal_mode)
        logger.info("数据库连接初始化完成")

        # 创建表（如果不存在）
        create_ctr_trials_details_table(db)
        logger.info("数据库表结构初始化完成")
        db.close()
    except Exception as e:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
        error_msg = f"数据库初始化失败: {e}"
        logger.error(error_msg)
        raise RuntimeError(error_msg) from e

    return database_path_str
