"""trials_institution_names 表：查询、统计与 upsert。"""

from typing import Any, Dict, List, Optional

from common.database import SQLiteClient

_TABLE = "trials_institution_names"


def count_all_names(db: SQLiteClient) -> int:
    """统计 trials_institution_names 表的记录总数。"""
    rows = db.query(f"SELECT COUNT(*) as count FROM {_TABLE}")
    if not rows:
        return 0
    try:
        return int(rows[0]["count"])
    except (TypeError, ValueError, KeyError):
        return 0


def fetch_all_names_range(
    db: SQLiteClient,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """分页查询 trials_institution_names 表的所有记录。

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
        ORDER BY id
        LIMIT ? OFFSET ?
    """
    rows = db.query(query_sql, (limit, offset))
    return rows if rows else []


def count_cn_match_candidates(db: SQLiteClient) -> int:
    """统计 trials_institution_names 中用于 cn_match 的候选记录数。

    规则：category=cn_pure 且 is_manual=0。
    """
    rows = db.query(
        f"SELECT COUNT(*) as count FROM {_TABLE} WHERE category = ? AND is_manual = 0",
        ("cn_pure",),
    )
    if not rows:
        return 0
    try:
        return int(rows[0]["count"])
    except (TypeError, ValueError, KeyError):
        return 0


def fetch_cn_match_candidates_range(
    db: SQLiteClient,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """分页查询 cn_match 候选记录。

    规则：category=cn_pure 且 is_manual=0。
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
    rows = db.query(query_sql, ("cn_pure", limit, offset))
    return rows if rows else []


def count_cn_similarity_candidates(db: SQLiteClient) -> int:
    """统计 trials_institution_names 中用于 cn_similarity 的候选记录数。

    规则：category=cn_pure 且 is_manual=0。
    """
    # 与 cn_match 候选集一致，但保持独立函数名便于语义区分
    return count_cn_match_candidates(db)


def fetch_cn_similarity_candidates_range(
    db: SQLiteClient,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """分页查询 cn_similarity 候选记录。

    规则：category=cn_pure 且 is_manual=0。
    """
    return fetch_cn_match_candidates_range(db, offset, limit)


def update_name_clean_name(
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


def update_name_category(
    db: SQLiteClient,
    record_id: int,
    category: str,
) -> None:
    """按 id 更新 category，同时刷新 updated_at。"""
    db.execute_and_commit(
        f"""
        UPDATE {_TABLE}
        SET category = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (category, record_id),
    )


def update_name_clean_name_and_manual(
    db: SQLiteClient,
    record_id: int,
    clean_name: str,
    is_manual: int = 1,
) -> None:
    """按 id 更新 clean_name 和 is_manual，同时刷新 updated_at。"""
    db.execute_and_commit(
        f"""
        UPDATE {_TABLE}
        SET clean_name = ?,
            is_manual = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (clean_name, is_manual, record_id),
    )


def update_name_location_and_manual(
    db: SQLiteClient,
    record_id: int,
    *,
    clean_name: Optional[str] = None,
    country: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
    address: Optional[str] = None,
    is_manual: int = 1,
) -> None:
    """按 id 更新 clean_name + 位置信息，并置 is_manual，同时刷新 updated_at。

    说明：
    - 仅当入参字段非 None 时才覆盖；为 None 则保留原字段值（避免误清空）。
    """
    db.execute_and_commit(
        f"""
        UPDATE {_TABLE}
        SET clean_name = COALESCE(?, clean_name),
            country = COALESCE(?, country),
            province = COALESCE(?, province),
            city = COALESCE(?, city),
            district = COALESCE(?, district),
            address = COALESCE(?, address),
            is_manual = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (clean_name, country, province, city, district, address, is_manual, record_id),
    )


def upsert_trials_institution_name(
    db: SQLiteClient,
    name: str,
    source: str,
    third_party_id: str,
    clean_name: Optional[str] = None,
    category: Optional[str] = None,
    country: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
    address: Optional[str] = None,
    is_manual: int = 0,
) -> bool:
    """按 (name, third_party_id, source) upsert 到 trials_institution_names 表。

    有则更新（有值优先），无则新增。
    当记录已存在时，category 不会被覆盖。
    当已有记录 is_manual=1 时，所有字段均不会被覆盖。

    Args:
        db: SQLite 客户端对象
        name: 机构名称（必填）
        source: 来源（如 cde_trials）
        third_party_id: 第三方 ID（如 registration_number）
        clean_name: 清洗后的名称
        category: 分类
        country: 国家
        province: 省份
        city: 城市
        district: 区县
        address: 地址
        is_manual: 是否手动维护（0=否，1=是）

    Returns:
        bool: 操作是否成功
    """
    n = (name or "").strip()
    if not n:
        return False

    db.execute_and_commit(
        """
        INSERT INTO trials_institution_names (
            name, clean_name, category,
            country, province, city, district, address,
            source, third_party_id, is_manual
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(name, third_party_id, source) DO UPDATE SET
            clean_name = CASE
                WHEN is_manual = 1 THEN clean_name
                ELSE COALESCE(
                    NULLIF(TRIM(COALESCE(excluded.clean_name, '')), ''),
                    clean_name
                )
            END,
            category = category,
            country = CASE
                WHEN is_manual = 1 THEN country
                ELSE COALESCE(
                    NULLIF(TRIM(COALESCE(excluded.country, '')), ''),
                    country
                )
            END,
            province = CASE
                WHEN is_manual = 1 THEN province
                ELSE COALESCE(
                    NULLIF(TRIM(COALESCE(excluded.province, '')), ''),
                    province
                )
            END,
            city = CASE
                WHEN is_manual = 1 THEN city
                ELSE COALESCE(
                    NULLIF(TRIM(COALESCE(excluded.city, '')), ''),
                    city
                )
            END,
            district = CASE
                WHEN is_manual = 1 THEN district
                ELSE COALESCE(
                    NULLIF(TRIM(COALESCE(excluded.district, '')), ''),
                    district
                )
            END,
            address = CASE
                WHEN is_manual = 1 THEN address
                ELSE COALESCE(
                    NULLIF(TRIM(COALESCE(excluded.address, '')), ''),
                    address
                )
            END,
            is_manual = CASE
                WHEN is_manual = 1 THEN 1
                ELSE excluded.is_manual
            END,
            updated_at = CASE
                WHEN is_manual = 1 THEN updated_at
                ELSE CURRENT_TIMESTAMP
            END
        """,
        (n, clean_name, category, country, province, city, district, address, source, third_party_id, is_manual),
    )
    return True
