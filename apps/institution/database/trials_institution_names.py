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
    """分页查询 trials_institution_names 表的所有记录（仅 is_manual=0）。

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
        WHERE is_manual = 0
        ORDER BY id
        LIMIT ? OFFSET ?
    """
    rows = db.query(query_sql, (limit, offset))
    return rows if rows else []


def count_candidates(
    db: SQLiteClient,
    *,
    category: str,
    is_manual: int = 0,
) -> int:
    """按条件统计候选记录数。

    典型用法：
    - cn_match / cn_similarity 候选集：category="cn_pure", is_manual=0
    """
    rows = db.query(
        f"SELECT COUNT(*) as count FROM {_TABLE} WHERE category = ? AND is_manual = ?",
        (category, is_manual),
    )
    if not rows:
        return 0
    try:
        return int(rows[0]["count"])
    except (TypeError, ValueError, KeyError):
        return 0


def fetch_grouped_clean_names(
    db: SQLiteClient,
    *,
    category: str,
    is_manual: int,
    min_count: int = 0,
) -> List[Dict[str, Any]]:
    """按 clean_name 分组查询记录列表，返回每个分组的名称和数量。

    Args:
        db: SQLite 客户端
        category: 分类（如 cn_pure）
        is_manual: 是否人工标记（0/1）
        min_count: 分组最小条数（含边界），默认 0 表示不过滤
    """
    min_count_val = max(0, int(min_count))
    query_sql = f"""
        SELECT clean_name,
               COUNT(*) AS count
        FROM {_TABLE}
        WHERE category = ?
          AND is_manual = ?
          AND TRIM(COALESCE(clean_name, '')) != ''
          AND source = 'cde_trials'
        GROUP BY clean_name
        HAVING COUNT(*) >= ?
        ORDER BY count DESC, clean_name
    """
    rows = db.query(query_sql, (category, is_manual, min_count_val))
    return rows if rows else []


def fetch_candidates_range(
    db: SQLiteClient,
    offset: int,
    limit: int,
    *,
    category: str,
    is_manual: int = 0,
) -> List[Dict[str, Any]]:
    """按条件分页查询候选记录（按 id 排序）。"""
    query_sql = f"""
        SELECT id, name, clean_name, category,
               country, province, city, district, address,
               source, third_party_id, is_manual,
               created_at, updated_at
        FROM {_TABLE}
        WHERE category = ?
          AND is_manual = ?
        ORDER BY id
        LIMIT ? OFFSET ?
    """
    rows = db.query(query_sql, (category, is_manual, limit, offset))
    return rows if rows else []


def update_location_fields(
    db: SQLiteClient,
    *,
    record_id: int,
    country: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
    only_when_not_manual: bool = True,
) -> int:
    """回写 country/province/city/district（仅当传入值非 None 时覆盖）。

    Args:
        db: SQLite 客户端
        record_id: trials_institution_names.id
        country/province/city/district: 要写入的字段（None 表示不覆盖该字段）
        only_when_not_manual: True 时仅更新 is_manual=0 的记录（默认 True）

    Returns:
        int: 是否执行更新（0/1）
    """
    if not (country or province or city or district):
        return 0

    where_manual = " AND is_manual = 0" if only_when_not_manual else ""
    db.execute_and_commit(
        f"""
        UPDATE {_TABLE}
        SET
            country = COALESCE(?, country),
            province = COALESCE(?, province),
            city = COALESCE(?, city),
            district = COALESCE(?, district),
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        {where_manual}
        """,
        (country, province, city, district, record_id),
    )
    # sqlite3 cursor.rowcount 在某些情况下不可靠；这里按“尝试回写一次”计为更新
    return 1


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


def bulk_update_by_clean_name(
    db: SQLiteClient,
    *,
    old_clean_name: str,
    new_clean_name: str,
    country: Optional[str],
    province: Optional[str],
    city: Optional[str],
    district: Optional[str],
    address: Optional[str],
    is_manual: int = 1,
) -> int:
    """按 old_clean_name 批量更新记录的 clean_name、地址信息和 is_manual。

    Args:
        db: SQLite 客户端
        old_clean_name: 原来的 clean_name（分组键）
        new_clean_name: 要写回的标准 clean_name
        country/province/city/district/address: 要写回的地址信息（None 表示不覆盖）
        is_manual: 新的 is_manual 值（默认 1）

    Returns:
        受影响的行数。
    """
    o = (old_clean_name or "").strip()
    n = (new_clean_name or "").strip()
    if not o or not n:
        return 0

    db.execute_and_commit(
        f"""
        UPDATE {_TABLE}
        SET
            clean_name = ?,
            country = COALESCE(?, country),
            province = COALESCE(?, province),
            city = COALESCE(?, city),
            district = COALESCE(?, district),
            address = COALESCE(?, address),
            is_manual = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE clean_name = ? and is_manual = 0 and category = 'cn_pure'
        """,
        (n, country, province, city, district, address, is_manual, o),
    )
    rows = db.query("SELECT changes() AS n")
    if not rows:
        return 0
    try:
        return int(rows[0]["n"] or 0)
    except (TypeError, ValueError, KeyError):
        return 0


def update_names_by_clean_name_to_standard(
    db: SQLiteClient,
    *,
    old_clean_name: str,
    new_clean_name: str,
    country: Optional[str],
    province: Optional[str],
    city: Optional[str],
    district: Optional[str],
    address: Optional[str],
    is_manual: int = 1,
    auto_commit: bool = True,
) -> int:
    """把 trials_institution_names 中某个 clean_name 的记录同步到标准机构字段，并置 is_manual=1.

    过滤条件:
    - clean_name = old_clean_name
    - is_manual = 0

    Args:
        auto_commit: 为 False 时仅执行 UPDATE，由调用方在同一连接上 commit/rollback

    Returns:
        受影响行数
    """
    o = (old_clean_name or "").strip()
    if not o:
        return 0
    n = (new_clean_name or "").strip()
    if not n:
        return 0

    sql = f"""
        UPDATE {_TABLE}
        SET
            clean_name = ?,
            country = ?,
            province = ?,
            city = ?,
            district = ?,
            address = ?,
            is_manual = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE clean_name = ?
          AND is_manual = 0
        """
    params = (n, country, province, city, district, address, is_manual, o)
    if auto_commit:
        db.execute_and_commit(sql, params)
    else:
        db.execute(sql, params)
    rows = db.query("SELECT changes() AS n")
    if not rows:
        return 0
    try:
        return int(rows[0].get("n") or 0)
    except (TypeError, ValueError, KeyError):
        return 0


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
    is_sync: int = 0,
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
            source, third_party_id, is_manual, is_sync
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            is_sync = CASE
                WHEN is_manual = 1 THEN is_sync
                ELSE excluded.is_sync
            END,
            updated_at = CASE
                WHEN is_manual = 1 THEN updated_at
                ELSE CURRENT_TIMESTAMP
            END
        """,
        (
            n,
            clean_name,
            category,
            country,
            province,
            city,
            district,
            address,
            source,
            third_party_id,
            is_manual,
            1 if int(is_sync) == 1 else 0,
        ),
    )
    return True
