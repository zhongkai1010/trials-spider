"""CHICTR 下载任务数据存储工具函数

提供数据库操作相关的工具函数。
"""

from typing import List, Optional, Tuple

from common.sqlite import SQLiteClient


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
