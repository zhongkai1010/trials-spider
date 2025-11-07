"""数据存储工具函数

提供数据库操作相关的工具函数，包括 CDE 和 CTR 两个模块的数据存储功能。
"""

import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from common.sqlite import SQLiteClient

logger = logging.getLogger(__name__)

# =============================================================================
# CDE 模块相关常量和函数
# =============================================================================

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


def ensure_database_file_exists(
    database_path: Path,
    create_if_not_exists: bool = True,
) -> bool:
    """确保数据库文件存在（如果不存在则创建目录）

    Args:
        database_path: 数据库文件路径
        create_if_not_exists: 如果数据库不存在是否创建目录

    Returns:
        bool: 是否成功（文件已存在或目录创建成功）
    """
    database_path_str = str(database_path)

    # 检查数据库是否存在
    db_exists = database_path.exists()
    if not db_exists:
        if create_if_not_exists:
            logger.info(f"数据库文件不存在，正在创建目录: {database_path_str}")
            # 确保数据库文件的父目录存在
            database_path.parent.mkdir(parents=True, exist_ok=True)
            return True
        else:
            logger.error(f"数据库文件不存在: {database_path_str}")
            return False
    else:
        logger.info(f"数据库文件已存在: {database_path_str}")
        return True


def create_cde_trials_table(db: SQLiteClient) -> None:
    """创建 cde_trials 数据表（如果不存在）

    Args:
        db: SQLite 客户端对象
    """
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
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """
    db.execute_and_commit(create_table_sql)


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

    # 重试机制：最多重试 3 次
    max_retries = 3
    retry_delay = 0.1  # 初始延迟 100ms

    for attempt in range(max_retries):
        try:
            exists = cde_trials_exists(db, registration_number)

            if exists:
                # 更新数据：更新所有字段并设置 updated_at
                set_clause = ", ".join([f"{field} = ?" for field in _CDE_DATA_FIELDS])
                update_sql = f"""
                UPDATE cde_trials SET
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
                    + _CDE_DATA_FIELDS
                    + ["created_at", "updated_at"]
                )
                placeholders_insert = (
                    ", ".join(["?"] * (len(_CDE_DATA_FIELDS) + 1))
                    + ", CURRENT_TIMESTAMP, CURRENT_TIMESTAMP"
                )
                insert_sql = f"""
                INSERT INTO cde_trials ({columns_insert})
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


# =============================================================================
# CTR 模块相关常量和函数
# =============================================================================

# CTR ctr_trials_details 数据表字段列表（排除 registration_number, created_at, updated_at）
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


def create_ctr_trials_table(db: SQLiteClient) -> None:
    """创建 ctr_trials 数据表（如果不存在）

    Args:
        db: SQLite 客户端对象
    """
    create_table_sql = """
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
    db.execute_and_commit(create_table_sql)


def ctr_trials_exists(db: SQLiteClient, registration_number: str) -> bool:
    """检查 ctr_trials 表中数据是否存在（根据 registration_number）

    Args:
        db: SQLite 客户端对象
        registration_number: 注册号

    Returns:
        bool: 如果数据存在返回 True，否则返回 False
    """
    query_sql = "SELECT 1 FROM ctr_trials WHERE registration_number = ? LIMIT 1"
    result = db.execute(query_sql, (registration_number,))
    return result.fetchone() is not None


def insert_ctr_trials_if_not_exists(db: SQLiteClient, data: dict) -> bool:
    """向 ctr_trials 表插入数据（仅在不存在时插入，存在则跳过）

    Args:
        db: SQLite 客户端对象
        data: 数据字典

    Returns:
        bool: 如果插入了新数据返回 True，如果已存在返回 False
    """
    registration_number = data.get("registration_number") or ""
    research_title = data.get("research_title") or ""
    institution = data.get("institution") or ""
    proj_id = data.get("id") or ""
    research_type = data.get("research_type") or ""
    registration_time = data.get("registration_time") or ""

    # 检查数据是否已存在
    if ctr_trials_exists(db, registration_number):
        return False

    # 插入新数据（is_download 默认为 0）
    # 使用24小时制格式的时间戳
    current_timestamp = _get_current_timestamp()
    insert_sql = """
    INSERT INTO ctr_trials (
        registration_number,
        research_title,
        institution,
        id,
        research_type,
        registration_time,
        is_download,
        created_at,
        updated_at
    ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
    """
    params = (
        registration_number,
        research_title,
        institution,
        proj_id,
        research_type,
        registration_time,
        current_timestamp,
        current_timestamp,
    )
    db.execute_and_commit(insert_sql, params)
    return True


def get_ctr_trials_undownloaded_count(db: SQLiteClient) -> int:
    """获取 ctr_trials 表中未下载的试验数据总数（is_download = 0）

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 未下载的数据总数
    """
    query_sql = """
    SELECT COUNT(*) 
    FROM ctr_trials 
    WHERE is_download = 0 AND id IS NOT NULL AND id != ''
    """
    result = db.execute(query_sql)
    row = result.fetchone()
    return row[0] if row else 0


def get_ctr_trials_undownloaded_data(
    db: SQLiteClient, limit: Optional[int] = None, offset: int = 0
) -> List[Tuple[str, str]]:
    """获取 ctr_trials 表中未下载的试验数据（is_download = 0），支持分页

    Args:
        db: SQLite 客户端对象
        limit: 每页数量限制，如果为 None 则返回所有数据
        offset: 偏移量，从第几条开始

    Returns:
        List[Tuple[str, str]]: 列表，每个元素为 (registration_number, id) 元组
    """
    if limit is not None:
        query_sql = """
        SELECT registration_number, id 
        FROM ctr_trials 
        WHERE is_download = 0 AND id IS NOT NULL AND id != ''
        ORDER BY registration_number
        LIMIT ? OFFSET ?
        """
        result = db.execute(query_sql, (limit, offset))
    else:
        query_sql = """
        SELECT registration_number, id 
        FROM ctr_trials 
        WHERE is_download = 0 AND id IS NOT NULL AND id != ''
        ORDER BY registration_number
        """
        result = db.execute(query_sql)

    rows = result.fetchall()
    return [(row[0], row[1]) for row in rows]


def update_ctr_trials_is_download(
    db: SQLiteClient, registration_number: str, is_download: int = 1
) -> None:
    """更新 ctr_trials 表的 is_download 字段

    Args:
        db: SQLite 客户端对象
        registration_number: 注册号
        is_download: 是否已下载（1=已下载，0=未下载）
    """
    update_sql = "UPDATE ctr_trials SET is_download = ? WHERE registration_number = ?"
    db.execute_and_commit(update_sql, (is_download, registration_number))


def batch_insert_or_update_ctr_trials(
    db: SQLiteClient, data_list: List[dict]
) -> tuple[int, int]:
    """批量插入或更新 ctr_trials 表数据（优化点 #3, #26）

    使用事务批量处理多条数据，大幅提升写入性能。
    添加重试机制处理数据库锁定问题。

    Args:
        db: SQLite 客户端对象
        data_list: 数据字典列表

    Returns:
        tuple: (插入数量, 更新数量)

    Raises:
        Exception: 如果重试后仍然失败
    """
    if not data_list:
        return 0, 0

    max_retries = 3
    retry_delay = 0.1  # 初始延迟 100ms

    for attempt in range(max_retries):
        try:
            insert_count = 0
            update_count = 0

            # 使用事务批量处理
            db.conn.execute("BEGIN TRANSACTION")

            try:
                current_timestamp = _get_current_timestamp()

                for data in data_list:
                    registration_number = data.get("registration_number") or ""
                    research_title = data.get("research_title") or ""
                    institution = data.get("institution") or ""
                    proj_id = data.get("id") or ""
                    research_type = data.get("research_type") or ""
                    registration_time = data.get("registration_time") or ""

                    # 检查是否存在
                    if ctr_trials_exists(db, registration_number):
                        # 更新 is_download = 0
                        update_sql = """
                        UPDATE ctr_trials SET 
                            is_download = 0,
                            updated_at = ?
                        WHERE registration_number = ?
                        """
                        db.conn.execute(
                            update_sql, (current_timestamp, registration_number)
                        )
                        update_count += 1
                    else:
                        # 插入新数据
                        insert_sql = """
                        INSERT INTO ctr_trials (
                            registration_number, research_title, institution, id,
                            research_type, registration_time, is_download,
                            created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
                        """
                        params = (
                            registration_number,
                            research_title,
                            institution,
                            proj_id,
                            research_type,
                            registration_time,
                            current_timestamp,
                            current_timestamp,
                        )
                        db.conn.execute(insert_sql, params)
                        insert_count += 1

                db.conn.execute("COMMIT")
                return insert_count, update_count

            except Exception as e:
                db.conn.execute("ROLLBACK")
                raise e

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

    # 理论上不会到达这里（所有重试都失败会抛出异常），但为了类型检查
    return 0, 0


def batch_update_ctr_trials_is_download(
    db: SQLiteClient,
    registration_numbers: List[str],
    is_download: int = 1,
) -> int:
    """批量更新 ctr_trials 表的 is_download 字段（优化点 #3, #26）

    使用事务批量更新多条记录，提升更新性能。

    Args:
        db: SQLite 客户端对象
        registration_numbers: 注册号列表
        is_download: 是否已下载（1=已下载，0=未下载）

    Returns:
        int: 更新的记录数
    """
    if not registration_numbers:
        return 0

    try:
        db.conn.execute("BEGIN TRANSACTION")

        current_timestamp = _get_current_timestamp()
        update_sql = """
        UPDATE ctr_trials 
        SET is_download = ?, updated_at = ?
        WHERE registration_number = ?
        """

        updated_count = 0
        for reg_num in registration_numbers:
            cursor = db.conn.execute(
                update_sql, (is_download, current_timestamp, reg_num)
            )
            updated_count += cursor.rowcount

        db.conn.execute("COMMIT")
        return updated_count

    except Exception as e:
        db.conn.execute("ROLLBACK")
        raise e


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
    except Exception:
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
