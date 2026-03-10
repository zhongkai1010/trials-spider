"""trials_institution_names 表中 category=eng_pure 的查询与统计。"""

from typing import Any, Dict, List

from common.database import SQLiteClient

_TABLE = "trials_institution_names"
_CATEGORY = "eng_pure"


def count_eng_pure_names(db: SQLiteClient) -> int:
    """统计 trials_institution_names 中 category=eng_pure 且 is_manual=0 的记录总数。"""
    rows = db.query(
        f"SELECT COUNT(*) as count FROM {_TABLE} WHERE category = ? AND is_manual = 0",
        (_CATEGORY,),
    )
    if not rows:
        return 0
    try:
        return int(rows[0]["count"])
    except (TypeError, ValueError, KeyError):
        return 0


def fetch_eng_pure_names_range(
    db: SQLiteClient,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """分页查询 trials_institution_names 中 category=eng_pure 且 is_manual=0 的记录。

    Args:
        db: SQLite 客户端对象
        offset: 偏移量（从第几条开始）
        limit: 限制返回的记录数

    Returns:
        List[Dict[str, Any]]: 记录列表，每行为字典
    """
    query_sql = f"""
        SELECT id, name, clean_name, category,
               country, province, city, district, address,
               source, third_party_id, is_manual,
               created_at, updated_at
        FROM {_TABLE}
        WHERE category = ?
          AND is_manual = 0
        ORDER BY id
        LIMIT ? OFFSET ?
    """
    rows = db.query(query_sql, (_CATEGORY, limit, offset))
    return rows if rows else []
