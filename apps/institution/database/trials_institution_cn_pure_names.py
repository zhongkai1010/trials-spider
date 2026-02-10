"""trials_institution_names 表中 category=cn_pure 的查询、统计与更新。"""

from typing import Any, Dict, List

from common.database import SQLiteClient

_TABLE = "trials_institution_names"
_CATEGORY = "cn_pure"


def count_cn_pure_names(db: SQLiteClient) -> int:
    """统计 trials_institution_names 中 category=cn_pure 的记录总数。

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 记录总数
    """
    rows = db.query(
        f"SELECT COUNT(*) as count FROM {_TABLE} WHERE category = ?",
        (_CATEGORY,),
    )
    if not rows:
        return 0
    try:
        return int(rows[0]["count"])
    except (TypeError, ValueError, KeyError):
        return 0


def fetch_cn_pure_names_range(
    db: SQLiteClient,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """分页查询 trials_institution_names 中 category=cn_pure 的记录。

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
        ORDER BY id
        LIMIT ? OFFSET ?
    """
    rows = db.query(query_sql, (_CATEGORY, limit, offset))
    return rows if rows else []


def update_cn_pure_name_clean_name(
    db: SQLiteClient,
    record_id: int,
    clean_name: str,
) -> None:
    """按 id 更新 clean_name，同时刷新 updated_at。"""
    db.execute_and_commit(
        f"""
        UPDATE {_TABLE}
        SET clean_name = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (clean_name, record_id),
    )


def update_cn_pure_name_address(
    db: SQLiteClient,
    record_id: int,
    province: str | None,
    city: str | None,
    district: str | None,
) -> None:
    """按 id 更新省市区，同时刷新 updated_at。"""
    db.execute_and_commit(
        f"""
        UPDATE {_TABLE}
        SET province = ?,
            city = ?,
            district = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (province, city, district, record_id),
    )
