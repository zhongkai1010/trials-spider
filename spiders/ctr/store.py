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
