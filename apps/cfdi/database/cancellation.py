"""cfdi_institution_cancellations 表：数据库操作函数。

用于存储机构注销记录。
"""

import sqlite3
from typing import List, Tuple

from common.sqlite import SQLiteClient


def get_all_registration_numbers(db: SQLiteClient) -> List[str]:
    """查询所有机构的注册号

    Args:
        db: SQLite 客户端对象

    Returns:
        List[str]: 注册号列表
    """
    query_sql = """
    SELECT registration_number
    FROM cfdi_institutions
    WHERE registration_number IS NOT NULL
      AND registration_number != ''
    """
    result = db.execute(query_sql)
    rows = result.fetchall()
    return [row[0] for row in rows if row[0]]


def get_institution_name_by_registration_number(db: SQLiteClient, registration_number: str) -> str:
    """根据注册号查询机构名称

    Args:
        db: SQLite 客户端对象
        registration_number: 注册号

    Returns:
        str: 机构名称，如果不存在则返回空字符串
    """
    query_sql = """
    SELECT institution_name
    FROM cfdi_institutions
    WHERE registration_number = ?
    LIMIT 1
    """
    result = db.execute(query_sql, (registration_number,))
    row = result.fetchone()
    return row[0] if row and row[0] else ""


def insert_cancellation_record(
    db: SQLiteClient,
    registration_number: str,
    institution_name: str,
    executed_at: str | None = None,
) -> bool:
    """插入注销记录

    Args:
        db: SQLite 客户端对象
        registration_number: 注册号
        institution_name: 机构名称
        executed_at: 执行时间（可选，默认为当前时间）

    Returns:
        bool: 是否插入成功

    Raises:
        sqlite3.Error: 如果数据库操作失败
    """
    insert_sql = """
    INSERT INTO cfdi_institution_cancellations (
        registration_number,
        institution_name,
        executed_at
    ) VALUES (?, ?, ?)
    """
    try:
        if executed_at is None:
            # 使用当前时间
            db.execute(insert_sql, (registration_number, institution_name, None))
        else:
            db.execute(insert_sql, (registration_number, institution_name, executed_at))
        db.conn.commit()
        return True
    except sqlite3.IntegrityError:
        # 如果记录已存在（虽然我们没有唯一约束，但可能有其他约束），回滚并返回 False
        db.conn.rollback()
        return False
    except sqlite3.Error:
        db.conn.rollback()
        raise


def check_cancellation_exists(db: SQLiteClient, registration_number: str) -> bool:
    """检查注销记录是否已存在

    Args:
        db: SQLite 客户端对象
        registration_number: 注册号

    Returns:
        bool: 如果记录已存在返回 True，否则返回 False
    """
    query_sql = """
    SELECT COUNT(*)
    FROM cfdi_institution_cancellations
    WHERE registration_number = ?
    """
    result = db.execute(query_sql, (registration_number,))
    row = result.fetchone()
    return row[0] > 0 if row else False
