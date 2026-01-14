"""
数据库操作模块(CFDI 下载版)

封装 CFDI 数据库操作函数，供 apps/cfdi_download 使用。
"""

from typing import List, Optional, Tuple

from common.sqlite import SQLiteClient


def get_cfdi_institutions_undownloaded_count(db: SQLiteClient) -> int:
    """获取 cfdi_institutions 表中未下载的机构数据总数（is_download = 0）

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 未下载的数据总数
    """
    query_sql = """
    SELECT COUNT(*) 
    FROM cfdi_institutions 
    WHERE is_download = 0 AND companyId IS NOT NULL AND companyId != ''
    """
    result = db.execute(query_sql)
    row = result.fetchone()
    return row[0] if row else 0


def get_cfdi_institutions_undownloaded_count_drug(db: SQLiteClient) -> int:
    """获取药物临床试验机构备案未下载的数据总数（is_download = 0，registration_number 包含"药临床机构备"）

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 未下载的药物数据总数
    """
    query_sql = """
    SELECT COUNT(*) 
    FROM cfdi_institutions 
    WHERE is_download = 0 
      AND companyId IS NOT NULL 
      AND companyId != ''
      AND registration_number LIKE '%药临床机构备%'
    """
    result = db.execute(query_sql)
    row = result.fetchone()
    return row[0] if row else 0


def get_cfdi_institutions_undownloaded_count_medical_device(db: SQLiteClient) -> int:
    """获取医疗器械临床试验机构备案未下载的数据总数（is_download = 0，registration_number 包含"械临机构备"）

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 未下载的医疗器械数据总数
    """
    query_sql = """
    SELECT COUNT(*) 
    FROM cfdi_institutions 
    WHERE is_download = 0 
      AND companyId IS NOT NULL 
      AND companyId != ''
      AND registration_number LIKE '%械临机构备%'
    """
    result = db.execute(query_sql)
    row = result.fetchone()
    return row[0] if row else 0


def get_cfdi_institutions_undownloaded_data(
    db: SQLiteClient, limit: Optional[int] = None, offset: int = 0
) -> List[Tuple[str, str]]:
    """获取 cfdi_institutions 表中未下载的机构数据（is_download = 0），支持分页

    Args:
        db: SQLite 客户端对象
        limit: 每页数量限制，如果为 None 则返回所有数据
        offset: 偏移量，从第几条开始

    Returns:
        List[Tuple[str, str]]: 列表，每个元素为 (registration_number, companyId) 元组
    """
    if limit is not None:
        query_sql = """
        SELECT registration_number, companyId 
        FROM cfdi_institutions 
        WHERE is_download = 0 AND companyId IS NOT NULL AND companyId != ''
        ORDER BY registration_number
        LIMIT ? OFFSET ?
        """
        result = db.execute(query_sql, (limit, offset))
    else:
        query_sql = """
        SELECT registration_number, companyId 
        FROM cfdi_institutions 
        WHERE is_download = 0 AND companyId IS NOT NULL AND companyId != ''
        ORDER BY registration_number
        """
        result = db.execute(query_sql)

    rows = result.fetchall()
    return [(row[0], row[1]) for row in rows]


def get_cfdi_institutions_undownloaded_data_drug(
    db: SQLiteClient, limit: Optional[int] = None, offset: int = 0
) -> List[Tuple[str, str]]:
    """获取药物临床试验机构备案未下载的数据（is_download = 0，registration_number 包含"药临床机构备"），支持分页

    Args:
        db: SQLite 客户端对象
        limit: 每页数量限制，如果为 None 则返回所有数据
        offset: 偏移量，从第几条开始

    Returns:
        List[Tuple[str, str]]: 列表，每个元素为 (registration_number, companyId) 元组
    """
    if limit is not None:
        query_sql = """
        SELECT registration_number, companyId 
        FROM cfdi_institutions 
        WHERE is_download = 0 
          AND companyId IS NOT NULL 
          AND companyId != ''
          AND registration_number LIKE '%药临床机构备%'
        ORDER BY registration_number
        LIMIT ? OFFSET ?
        """
        result = db.execute(query_sql, (limit, offset))
    else:
        query_sql = """
        SELECT registration_number, companyId 
        FROM cfdi_institutions 
        WHERE is_download = 0 
          AND companyId IS NOT NULL 
          AND companyId != ''
          AND registration_number LIKE '%药临床机构备%'
        ORDER BY registration_number
        """
        result = db.execute(query_sql)

    rows = result.fetchall()
    return [(row[0], row[1]) for row in rows]


def get_cfdi_institutions_undownloaded_data_medical_device(
    db: SQLiteClient, limit: Optional[int] = None, offset: int = 0
) -> List[Tuple[str, str]]:
    """获取医疗器械临床试验机构备案未下载的数据（is_download = 0，registration_number 包含"械临机构备"），支持分页

    Args:
        db: SQLite 客户端对象
        limit: 每页数量限制，如果为 None 则返回所有数据
        offset: 偏移量，从第几条开始

    Returns:
        List[Tuple[str, str]]: 列表，每个元素为 (registration_number, companyId) 元组
    """
    if limit is not None:
        query_sql = """
        SELECT registration_number, companyId 
        FROM cfdi_institutions 
        WHERE is_download = 0 
          AND companyId IS NOT NULL 
          AND companyId != ''
          AND registration_number LIKE '%械临机构备%'
        ORDER BY registration_number
        LIMIT ? OFFSET ?
        """
        result = db.execute(query_sql, (limit, offset))
    else:
        query_sql = """
        SELECT registration_number, companyId 
        FROM cfdi_institutions 
        WHERE is_download = 0 
          AND companyId IS NOT NULL 
          AND companyId != ''
          AND registration_number LIKE '%械临机构备%'
        ORDER BY registration_number
        """
        result = db.execute(query_sql)

    rows = result.fetchall()
    return [(row[0], row[1]) for row in rows]


def update_cfdi_institution_is_download(
    db: SQLiteClient, registration_number: str, is_download: int = 1
) -> None:
    """更新 cfdi_institutions 表的 is_download 字段

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号
        is_download: 是否已下载（0=未下载，1=已下载），默认为 1
    """
    update_sql = """
    UPDATE cfdi_institutions 
    SET is_download = ? 
    WHERE registration_number = ?
    """
    db.execute_and_commit(update_sql, (is_download, registration_number))


def batch_update_cfdi_institutions_is_download(
    db: SQLiteClient, registration_numbers: List[str], is_download: int = 1
) -> int:
    """批量更新 cfdi_institutions 表的 is_download 字段

    Args:
        db: SQLite 客户端对象
        registration_numbers: 备案号列表
        is_download: 是否已下载（0=未下载，1=已下载），默认为 1

    Returns:
        int: 成功更新的记录数
    """
    if not registration_numbers:
        return 0

    # 使用事务批量更新
    db.conn.execute("BEGIN TRANSACTION")
    try:
        update_sql = """
        UPDATE cfdi_institutions 
        SET is_download = ? 
        WHERE registration_number = ?
        """
        updated_count = 0
        for registration_number in registration_numbers:
            db.cursor.execute(update_sql, (is_download, registration_number))
            updated_count += db.cursor.rowcount
        db.conn.commit()
        return updated_count
    except Exception:
        db.conn.rollback()
        raise
