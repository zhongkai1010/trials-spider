"""
数据库操作模块（CFDI 解析版）

封装 CFDI 数据库操作函数，供 apps/cfdi_parser 使用。
"""

from typing import List, Tuple

from common.sqlite import DatabaseConfig, SQLiteClient


def get_cfdi_institutions_unanalyzed_data(
    db: SQLiteClient, limit: int | None = None, offset: int = 0
) -> List[Tuple[str]]:
    """获取 cfdi_institutions 表中未分析的数据（is_download=1 且 is_analyzed=0），支持分页

    Args:
        db: SQLite 客户端对象
        limit: 每页数量限制，如果为 None 则返回所有数据
        offset: 偏移量，从第几条开始

    Returns:
        List[Tuple[str]]: 列表，每个元素为 (registration_number,) 元组
    """
    if limit is not None:
        query_sql = """
        SELECT registration_number 
        FROM cfdi_institutions 
        WHERE is_download = 1 AND is_analyzed = 0
        ORDER BY registration_number
        LIMIT ? OFFSET ?
        """
        result = db.execute(query_sql, (limit, offset))
    else:
        query_sql = """
        SELECT registration_number 
        FROM cfdi_institutions 
        WHERE is_download = 1 AND is_analyzed = 0
        ORDER BY registration_number
        """
        result = db.execute(query_sql)

    rows = result.fetchall()
    return [(row[0],) for row in rows]


def get_cfdi_institutions_unanalyzed_count(db: SQLiteClient) -> int:
    """获取 cfdi_institutions 表中未分析的数据总数（is_download=1 且 is_analyzed=0）

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 未分析的数据总数
    """
    query_sql = """
    SELECT COUNT(*) 
    FROM cfdi_institutions 
    WHERE is_download = 1 AND is_analyzed = 0
    """
    result = db.execute(query_sql)
    row = result.fetchone()
    return row[0] if row else 0


def update_cfdi_institution_is_analyzed(
    db: SQLiteClient, registration_number: str, is_analyzed: int = 1
) -> None:
    """更新 cfdi_institutions 表的 is_analyzed 字段

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号
        is_analyzed: 是否已分析（0=未分析，1=已分析），默认为 1
    """
    update_sql = """
    UPDATE cfdi_institutions 
    SET is_analyzed = ?, updated_at = CURRENT_TIMESTAMP
    WHERE registration_number = ?
    """
    db.execute_and_commit(update_sql, (is_analyzed, registration_number))


def update_cfdi_institution_data(
    db: SQLiteClient, registration_number: str, data: dict
) -> None:
    """更新 cfdi_institutions 表的数据字段

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号
        data: 数据字典，包含要更新的字段
    """
    # 构建更新字段
    update_fields = []
    update_values = []

    # 可更新的字段列表
    updatable_fields = [
        "institution_name",
        "institution_level",
        "address",
        "other_address",
        "contact_person",
        "contact_info",
        "first_registration_time",
        "registration_time",
        "registration_status",
        "registered_specialty_and_principal_investigator",
        "supervision_inspection_info",
    ]

    for field in updatable_fields:
        if field in data:
            update_fields.append(f"{field} = ?")
            update_values.append(data[field])

    if not update_fields:
        return  # 没有要更新的字段

    # 添加 updated_at
    update_fields.append("updated_at = CURRENT_TIMESTAMP")
    update_values.append(registration_number)

    update_sql = f"""
    UPDATE cfdi_institutions 
    SET {", ".join(update_fields)}
    WHERE registration_number = ?
    """
    db.execute_and_commit(update_sql, tuple(update_values))
