"""CHICTR 数据存储工具函数

提供数据库操作相关的工具函数。
"""

from datetime import datetime
from typing import List, Optional, Tuple

from common.sqlite import SQLiteClient


def initialize_database(database_path: str, use_wal_mode: bool = True) -> SQLiteClient:
    """初始化数据库连接

    Args:
        database_path: 数据库文件路径
        use_wal_mode: 是否启用 WAL 模式

    Returns:
        SQLiteClient: 数据库连接对象
    """
    thread_db = SQLiteClient(database_path)
    thread_db.conn.execute("PRAGMA busy_timeout = 30000")

    if use_wal_mode:
        thread_db.execute_and_commit("PRAGMA journal_mode=WAL")

    return thread_db


def _get_current_timestamp() -> str:
    """获取当前时间戳（24小时制格式）

    Returns:
        str: 格式为 'YYYY-MM-DD HH:MM:SS' 的时间字符串（24小时制）
    """
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def create_chictr_trials_table(db: SQLiteClient) -> None:
    """创建 chictr_trials 数据表（如果不存在）

    Args:
        db: SQLite 客户端对象
    """
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS chictr_trials (
        registration_number TEXT PRIMARY KEY,
        research_title TEXT,
        institution TEXT,
        id TEXT,
        research_type TEXT,
        registration_time DATE,
        is_parsed INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """
    db.execute_and_commit(create_table_sql)

    # 如果表已存在但没有 is_parsed 字段，则添加该字段
    try:
        db.execute_and_commit(
            "ALTER TABLE chictr_trials ADD COLUMN is_parsed INTEGER DEFAULT 0"
        )
    except Exception:
        # 字段已存在或表不存在，忽略错误
        pass


def chictr_trials_exists(db: SQLiteClient, registration_number: str) -> bool:
    """检查 chictr_trials 表中数据是否存在（根据 registration_number）

    Args:
        db: SQLite 客户端对象
        registration_number: 注册号

    Returns:
        bool: 如果数据存在返回 True，否则返回 False
    """
    query_sql = "SELECT 1 FROM chictr_trials WHERE registration_number = ? LIMIT 1"
    result = db.execute(query_sql, (registration_number,))
    return result.fetchone() is not None


def insert_chictr_trials_if_not_exists(db: SQLiteClient, data: dict) -> bool:
    """向 chictr_trials 表插入数据（仅在不存在时插入，存在则跳过）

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
    if chictr_trials_exists(db, registration_number):
        return False

    # 插入新数据（is_parsed 默认为 0）
    # 使用24小时制格式的时间戳
    current_timestamp = _get_current_timestamp()
    insert_sql = """
    INSERT INTO chictr_trials (
        registration_number,
        research_title,
        institution,
        id,
        research_type,
        registration_time,
        is_parsed,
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


def get_chictr_trials_unparsed_count(db: SQLiteClient) -> int:
    """获取 chictr_trials 表中未解析的试验数据总数（is_parsed = 0）

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 未解析的数据总数
    """
    query_sql = """
    SELECT COUNT(*) 
    FROM chictr_trials 
    WHERE is_parsed = 0 AND id IS NOT NULL AND id != ''
    """
    result = db.execute(query_sql)
    row = result.fetchone()
    return row[0] if row else 0


def get_chictr_trials_unparsed_data(
    db: SQLiteClient, limit: Optional[int] = None, offset: int = 0
) -> List[Tuple[str, str]]:
    """获取 chictr_trials 表中未解析的试验数据（is_parsed = 0），支持分页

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
        FROM chictr_trials 
        WHERE is_parsed = 0 AND id IS NOT NULL AND id != ''
        ORDER BY registration_number
        LIMIT ? OFFSET ?
        """
        result = db.execute(query_sql, (limit, offset))
    else:
        query_sql = """
        SELECT registration_number, id 
        FROM chictr_trials 
        WHERE is_parsed = 0 AND id IS NOT NULL AND id != ''
        ORDER BY registration_number
        """
        result = db.execute(query_sql)

    rows = result.fetchall()
    return [(row[0], row[1]) for row in rows]


def update_chictr_trials_is_parsed(
    db: SQLiteClient, registration_number: str, is_parsed: int = 1
) -> None:
    """更新 chictr_trials 表的 is_parsed 字段

    Args:
        db: SQLite 客户端对象
        registration_number: 注册号
        is_parsed: 是否已解析（1=已解析，0=未解析）
    """
    update_sql = "UPDATE chictr_trials SET is_parsed = ? WHERE registration_number = ?"
    db.execute_and_commit(update_sql, (is_parsed, registration_number))


def create_chictr_trials_details_table(db: SQLiteClient) -> None:
    """创建 chictr_trials_details 数据表（如果不存在）

    Args:
        db: SQLite 客户端对象
    """
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS chictr_trials_details (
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
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (registration_number) REFERENCES chictr_trials(registration_number)
    )
    """
    db.execute_and_commit(create_table_sql)


def chictr_trials_details_exists(db: SQLiteClient, registration_number: str) -> bool:
    """检查 chictr_trials_details 表中数据是否存在（根据 registration_number）

    Args:
        db: SQLite 客户端对象
        registration_number: 注册号

    Returns:
        bool: 如果数据存在返回 True，否则返回 False
    """
    query_sql = (
        "SELECT 1 FROM chictr_trials_details WHERE registration_number = ? LIMIT 1"
    )
    result = db.execute(query_sql, (registration_number,))
    return result.fetchone() is not None


def insert_or_replace_chictr_trials_details(db: SQLiteClient, data: dict) -> bool:
    """插入或替换 chictr_trials_details 表数据（根据 registration_number 判断是否存在，存在则更新，不存在则插入）

    Args:
        db: SQLite 客户端对象
        data: 数据字典

    Returns:
        bool: True=插入新数据，False=更新已存在数据
    """
    registration_number = data.get("registration_number") or ""
    if not registration_number:
        raise ValueError("registration_number 不能为空")

    exists = chictr_trials_details_exists(db, registration_number)

    # 定义所有字段（排除 registration_number, created_at, updated_at）
    fields = [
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

    # 获取字段值
    field_values = [data.get(field, "") or "" for field in fields]

    if exists:
        # 更新数据
        set_clause = ", ".join([f"{field} = ?" for field in fields])
        update_sql = f"""
        UPDATE chictr_trials_details SET
            {set_clause},
            updated_at = CURRENT_TIMESTAMP
        WHERE registration_number = ?
        """
        params = tuple(field_values) + (registration_number,)
        db.execute_and_commit(update_sql, params)
        return False  # 返回 False 表示更新
    else:
        # 插入新数据
        columns = ", ".join(
            ["registration_number"] + fields + ["created_at", "updated_at"]
        )
        placeholders = (
            ", ".join(["?"] * (len(fields) + 1))
            + ", CURRENT_TIMESTAMP, CURRENT_TIMESTAMP"
        )
        insert_sql = f"""
        INSERT INTO chictr_trials_details ({columns})
        VALUES ({placeholders})
        """
        params = (registration_number,) + tuple(field_values)
        db.execute_and_commit(insert_sql, params)
        return True  # 返回 True 表示插入
