"""ctr_trials_institutions 表：查询与分页功能。"""

from typing import Any, Dict, List

from common.database import SQLiteClient


def count_ctr_trials_institutions(db: SQLiteClient) -> int:
    """统计 ctr_trials_institutions 表中的总记录数。

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 总记录数
    """
    count_sql = "SELECT COUNT(*) as count FROM ctr_trials_institutions"
    rows = db.query(count_sql)
    if not rows:
        return 0
    try:
        return int(rows[0]["count"])
    except (TypeError, ValueError, KeyError):
        return 0


def fetch_ctr_trials_institutions_range(
    db: SQLiteClient,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """根据范围查询 ctr_trials_institutions 记录。

    Args:
        db: SQLite 客户端对象
        offset: 偏移量（从第几条开始）
        limit: 限制返回的记录数

    Returns:
        List[Dict[str, Any]]: 记录列表，每行为字典
    """
    query_sql = """
        SELECT id, registration_number, institution_name, organization_level,
               country, province, city, district, address, is_lead_unit,
               created_at, updated_at
        FROM ctr_trials_institutions
        ORDER BY id
        LIMIT ? OFFSET ?
    """
    rows = db.query(query_sql, (limit, offset))
    return rows if rows else []
