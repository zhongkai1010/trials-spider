"""cfdi_institutions 表：查询与分页功能。"""

from typing import Any, Dict, List

from common.database import SQLiteClient


def count_cfdi_institutions(db: SQLiteClient) -> int:
    """统计 cfdi_institutions 表中的总记录数。

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 总记录数
    """
    count_sql = "SELECT COUNT(*) as count FROM cfdi_institutions"
    rows = db.query(count_sql)
    if not rows:
        return 0
    try:
        return int(rows[0]["count"])
    except (TypeError, ValueError, KeyError):
        return 0


def fetch_cfdi_institutions_range(
    db: SQLiteClient,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """根据范围查询 cfdi_institutions 记录。

    Args:
        db: SQLite 客户端对象
        offset: 偏移量（从第几条开始）
        limit: 限制返回的记录数

    Returns:
        List[Dict[str, Any]]: 记录列表，每行为字典
    """
    query_sql = """
        SELECT id, companyId, registration_number, institution_name, institution_level,
               province, city, district, address, other_address, contact_person,
               contact_info, first_registration_time, registration_time, registration_status,
               registered_specialty_and_principal_investigator, supervision_inspection_info,
               is_update, is_download, is_manual, is_deleted, is_parsed,
               created_at, updated_at
        FROM cfdi_institutions
        ORDER BY id
        LIMIT ? OFFSET ?
    """
    rows = db.query(query_sql, (limit, offset))
    return rows if rows else []


def fetch_cfdi_institutions_all(db: SQLiteClient) -> List[Dict[str, Any]]:
    """读取 cfdi_institutions 表的全部记录（不分页）。"""
    query_sql = """
        SELECT id, companyId, registration_number, institution_name, institution_level,
               province, city, district, address, other_address, contact_person,
               contact_info, first_registration_time, registration_time, registration_status,
               registered_specialty_and_principal_investigator, supervision_inspection_info,
               is_update, is_download, is_manual, is_deleted, is_parsed,
               created_at, updated_at
        FROM cfdi_institutions
        ORDER BY id
    """
    rows = db.query(query_sql)
    return rows if rows else []
