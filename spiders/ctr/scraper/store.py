"""CHICTR 数据存储工具函数

提供数据库操作相关的工具函数。
"""

from common.sqlite import SQLiteClient


def create_chictr_trials_table_if_not_exists(db: SQLiteClient) -> None:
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


def check_chictr_trials_data_exists(db: SQLiteClient, registration_number: str) -> bool:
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


def insert_chictr_trials_data_if_not_exists(db: SQLiteClient, data: dict) -> bool:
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
    exists = check_chictr_trials_data_exists(db, registration_number)
    if exists:
        # 已存在，跳过
        return False

    # 插入新数据（is_parsed 默认为 0）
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
    ) VALUES (?, ?, ?, ?, ?, ?, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
    """
    params = (
        registration_number,
        research_title,
        institution,
        proj_id,
        research_type,
        registration_time,
    )
    db.execute_and_commit(insert_sql, params)
    return True
