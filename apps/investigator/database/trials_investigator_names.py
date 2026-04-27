"""trials_investigator_names 表: 查询、统计与 upsert."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from common.database import SQLiteClient
from common.str_utils import val

_TABLE = "trials_investigator_names"


def count_cde_trials_investigators(db: SQLiteClient) -> int:
    """统计 cde_trials_investigators 的可处理记录数。"""
    rows = db.query(
        """
        SELECT COUNT(*) AS count
        FROM cde_trials_investigators
        WHERE TRIM(COALESCE(registration_number, '')) != ''
          AND TRIM(COALESCE(institution_name, '')) != ''
          AND TRIM(COALESCE(name, '')) != ''
        """
    )
    if not rows:
        return 0
    try:
        return int(rows[0]["count"] or 0)
    except (TypeError, ValueError, KeyError):
        return 0


def fetch_cde_trials_investigators_range(
    db: SQLiteClient,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """分页读取 cde_trials_investigators。"""
    rows = db.query(
        """
        SELECT
            id,
            registration_number,
            institution_name,
            name,
            degree,
            professional_title,
            phone,
            email,
            country_or_region,
            province,
            city,
            postal_address
        FROM cde_trials_investigators
        WHERE TRIM(COALESCE(registration_number, '')) != ''
          AND TRIM(COALESCE(institution_name, '')) != ''
          AND TRIM(COALESCE(name, '')) != ''
        ORDER BY id
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    )
    return rows if rows else []


def count_ctr_trials_investigators(db: SQLiteClient) -> int:
    """统计 ctr_trials_investigators 的可处理记录数。"""
    rows = db.query(
        """
        SELECT COUNT(*) AS count
        FROM ctr_trials_investigators
        WHERE TRIM(COALESCE(registration_number, '')) != ''
          AND TRIM(COALESCE(institution_name, '')) != ''
          AND TRIM(COALESCE(investigator_name, '')) != ''
        """
    )
    if not rows:
        return 0
    try:
        return int(rows[0]["count"] or 0)
    except (TypeError, ValueError, KeyError):
        return 0


def fetch_ctr_trials_investigators_range(
    db: SQLiteClient,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """分页读取 ctr_trials_investigators。"""
    rows = db.query(
        """
        SELECT
            id,
            registration_number,
            institution_name,
            investigator_name,
            phone,
            fax,
            email,
            country,
            province,
            city,
            district,
            address
        FROM ctr_trials_investigators
        WHERE TRIM(COALESCE(registration_number, '')) != ''
          AND TRIM(COALESCE(institution_name, '')) != ''
          AND TRIM(COALESCE(investigator_name, '')) != ''
        ORDER BY id
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    )
    return rows if rows else []


def upsert_trials_investigator_name(
    db: SQLiteClient,
    *,
    name: str,
    source: str,
    third_party_id: str,
    institution_name: Optional[str] = None,
    clean_name: Optional[str] = None,
    institution_clean_name: Optional[str] = None,
    degree: Optional[str] = None,
    title: Optional[str] = None,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    specialty_name: Optional[str] = None,
    category: Optional[str] = None,
    country: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
    address: Optional[str] = None,
    is_manual: int = 0,
    is_sync: int = 0,
) -> str:
    """按 (name, institution_name, source, third_party_id) upsert 研究者记录.

    Returns:
        inserted | updated | skipped
    """
    n = (name or "").strip()
    src = (source or "").strip()
    third_id = (third_party_id or "").strip()
    ins = (institution_name or "").strip()
    if not n or not src or not third_id:
        return "skipped"

    existed = db.query(
        f"""
        SELECT 1
        FROM {_TABLE}
        WHERE name = ? AND institution_name = ? AND source = ? AND third_party_id = ?
        LIMIT 1
        """,
        (n, val(ins), src, third_id),
    )
    db.execute_and_commit(
        f"""
        INSERT INTO {_TABLE} (
            name,
            clean_name,
            institution_name,
            institution_clean_name,
            degree,
            title,
            phone,
            email,
            specialty_name,
            category,
            source,
            third_party_id,
            country,
            province,
            city,
            district,
            address,
            is_manual,
            is_sync
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(name, institution_name, source, third_party_id) DO UPDATE SET
            clean_name = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.clean_name
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.clean_name, '')), ''), {_TABLE}.clean_name)
            END,
            institution_clean_name = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.institution_clean_name
                ELSE COALESCE(
                    NULLIF(TRIM(COALESCE(excluded.institution_clean_name, '')), ''),
                    {_TABLE}.institution_clean_name
                )
            END,
            degree = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.degree
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.degree, '')), ''), {_TABLE}.degree)
            END,
            title = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.title
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.title, '')), ''), {_TABLE}.title)
            END,
            phone = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.phone
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.phone, '')), ''), {_TABLE}.phone)
            END,
            email = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.email
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.email, '')), ''), {_TABLE}.email)
            END,
            specialty_name = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.specialty_name
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.specialty_name, '')), ''), {_TABLE}.specialty_name)
            END,
            category = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.category
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.category, '')), ''), {_TABLE}.category)
            END,
            country = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.country
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.country, '')), ''), {_TABLE}.country)
            END,
            province = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.province
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.province, '')), ''), {_TABLE}.province)
            END,
            city = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.city
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.city, '')), ''), {_TABLE}.city)
            END,
            district = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.district
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.district, '')), ''), {_TABLE}.district)
            END,
            address = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.address
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.address, '')), ''), {_TABLE}.address)
            END,
            is_manual = CASE
                WHEN {_TABLE}.is_manual = 1 THEN 1
                ELSE excluded.is_manual
            END,
            is_sync = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.is_sync
                ELSE excluded.is_sync
            END,
            updated_at = CASE
                WHEN {_TABLE}.is_manual = 1 THEN {_TABLE}.updated_at
                ELSE CURRENT_TIMESTAMP
            END
        """,
        (
            n,
            val(clean_name),
            val(ins),
            val(institution_clean_name),
            val(degree),
            val(title),
            val(phone),
            val(email),
            val(specialty_name),
            val(category),
            src,
            third_id,
            val(country),
            val(province),
            val(city),
            val(district),
            val(address),
            1 if int(is_manual) == 1 else 0,
            1 if int(is_sync) == 1 else 0,
        ),
    )
    changed = db.query("SELECT changes() AS n")
    num = int((changed[0]["n"] if changed else 0) or 0)
    if num == 0:
        return "skipped"
    return "updated" if existed else "inserted"


def count_trials_investigator_names(db: SQLiteClient) -> int:
    """统计 trials_investigator_names 表总行数。"""
    rows = db.query(
        f"""
        SELECT COUNT(*) AS count
        FROM {_TABLE}
        """
    )
    if not rows:
        return 0
    try:
        return int(rows[0]["count"] or 0)
    except (TypeError, ValueError, KeyError):
        return 0


def count_trials_investigator_names_by_category(
    db: SQLiteClient,
    *,
    category: str,
) -> int:
    """按 category 统计 trials_investigator_names 行数。

    Args:
        db: 主库客户端。
        category: category 字段精确匹配值（如 ``cn_eng_mixed``）。

    Returns:
        匹配行数。
    """
    cat = (category or "").strip()
    if not cat:
        return 0
    rows = db.query(
        f"""
        SELECT COUNT(*) AS count
        FROM {_TABLE}
        WHERE category = ?
        """,
        (cat,),
    )
    if not rows:
        return 0
    try:
        return int(rows[0]["count"] or 0)
    except (TypeError, ValueError, KeyError):
        return 0


def fetch_trials_investigator_names_all_by_category(
    db: SQLiteClient,
    *,
    category: str,
) -> List[Dict[str, Any]]:
    """按 category 读取 trials_investigator_names 全列（ORDER BY id）。

    Args:
        db: 主库客户端。
        category: category 字段精确匹配值。

    Returns:
        行字典列表；category 为空时返回空列表。
    """
    cat = (category or "").strip()
    if not cat:
        return []
    rows = db.query(
        f"""
        SELECT *
        FROM {_TABLE}
        WHERE category = ?
        ORDER BY id
        """,
        (cat,),
    )
    return rows if rows else []


def fetch_trials_investigator_names_range(
    db: SQLiteClient,
    *,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """按 id 顺序分页读取 trials_investigator_names（机构名称规范化用）。"""
    rows = db.query(
        f"""
        SELECT
            id,
            institution_name,
            institution_clean_name,
            country,
            province,
            city,
            district,
            address,
            is_manual
        FROM {_TABLE}
        ORDER BY id
        LIMIT ? OFFSET ?
        """,
        (max(0, int(limit)), max(0, int(offset))),
    )
    return rows if rows else []


def fetch_trials_investigator_names_for_classify_range(
    db: SQLiteClient,
    *,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """按 id 顺序分页读取分类所需字段。"""
    rows = db.query(
        f"""
        SELECT
            id,
            clean_name,
            category,
            is_manual
        FROM {_TABLE}
        ORDER BY id
        LIMIT ? OFFSET ?
        """,
        (max(0, int(limit)), max(0, int(offset))),
    )
    return rows if rows else []


def fetch_trials_investigator_names_for_cn_match_range(
    db: SQLiteClient,
    *,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """按 id 顺序分页读取中文名称匹配所需字段。"""
    rows = db.query(
        f"""
        SELECT
            id,
            clean_name,
            institution_clean_name,
            is_manual
        FROM {_TABLE}
        ORDER BY id
        LIMIT ? OFFSET ?
        """,
        (max(0, int(limit)), max(0, int(offset))),
    )
    return rows if rows else []


def update_investigator_name_institution_by_id(
    db: SQLiteClient,
    *,
    row_id: int,
    institution_clean_name: Optional[str],
    country: Optional[str],
    province: Optional[str],
    city: Optional[str],
    district: Optional[str],
    address: Optional[str],
) -> bool:
    """按主键更新 trials_investigator_names 的机构与区划字段（仅 is_manual=0）。

    Args:
        db: 主库客户端。
        row_id: trials_investigator_names.id。
        institution_clean_name: 机构规范名。
        country, province, city, district, address: 行政区划与地址。

    Returns:
        是否实际更新了至少一行。
    """
    db.execute_and_commit(
        f"""
        UPDATE {_TABLE}
        SET
            institution_clean_name = ?,
            country = ?,
            province = ?,
            city = ?,
            district = ?,
            address = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ? AND is_manual = 0
        """,
        (
            val(institution_clean_name),
            val(country),
            val(province),
            val(city),
            val(district),
            val(address),
            int(row_id),
        ),
    )
    changed = db.query("SELECT changes() AS n")
    try:
        num = int((changed[0]["n"] if changed else 0) or 0)
    except (TypeError, ValueError, KeyError):
        num = 0
    return num > 0


def update_trials_investigator_name_category_by_id(
    db: SQLiteClient,
    *,
    row_id: int,
    category: Optional[str],
) -> bool:
    """按主键更新 trials_investigator_names.category（仅 is_manual=0）。"""
    db.execute_and_commit(
        f"""
        UPDATE {_TABLE}
        SET
            category = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ? AND is_manual = 0
        """,
        (
            val(category),
            int(row_id),
        ),
    )
    changed = db.query("SELECT changes() AS n")
    try:
        num = int((changed[0]["n"] if changed else 0) or 0)
    except (TypeError, ValueError, KeyError):
        num = 0
    return num > 0


def update_trials_investigator_name_is_manual_by_id(
    db: SQLiteClient,
    *,
    row_id: int,
    is_manual: int,
) -> bool:
    """按主键更新 trials_investigator_names.is_manual。"""
    manual_value = 1 if int(is_manual) == 1 else 0
    db.execute_and_commit(
        f"""
        UPDATE {_TABLE}
        SET
            is_manual = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (
            manual_value,
            int(row_id),
        ),
    )
    changed = db.query("SELECT changes() AS n")
    try:
        num = int((changed[0]["n"] if changed else 0) or 0)
    except (TypeError, ValueError, KeyError):
        num = 0
    return num > 0


def update_trials_investigator_name_clean_name_by_id(
    db: SQLiteClient,
    *,
    row_id: int,
    clean_name: Optional[str],
) -> bool:
    """按主键更新 trials_investigator_names.clean_name（仅 is_manual=0）。

    Args:
        db: 主库客户端。
        row_id: trials_investigator_names.id。
        clean_name: 规范化后的 clean_name。

    Returns:
        是否实际更新了至少一行。
    """
    db.execute_and_commit(
        f"""
        UPDATE {_TABLE}
        SET
            clean_name = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ? AND is_manual = 0
        """,
        (
            val(clean_name),
            int(row_id),
        ),
    )
    changed = db.query("SELECT changes() AS n")
    try:
        num = int((changed[0]["n"] if changed else 0) or 0)
    except (TypeError, ValueError, KeyError):
        num = 0
    return num > 0


def delete_trials_investigator_name_by_id(
    db: SQLiteClient,
    *,
    row_id: int,
) -> bool:
    """按主键删除 trials_investigator_names 记录（仅 is_manual=0）。"""
    db.execute_and_commit(
        f"""
        DELETE FROM {_TABLE}
        WHERE id = ? AND is_manual = 0
        """,
        (int(row_id),),
    )
    changed = db.query("SELECT changes() AS n")
    try:
        num = int((changed[0]["n"] if changed else 0) or 0)
    except (TypeError, ValueError, KeyError):
        num = 0
    return num > 0


def update_trials_investigator_names_clean_name_by_category(
    db: SQLiteClient,
    *,
    category: str,
    clean_name: Optional[str],
) -> int:
    """按 category 批量更新 trials_investigator_names 的 clean_name（仅 is_manual=0）。

    Args:
        db: 主库客户端。
        category: category 精确匹配值。
        clean_name: 要写入的 clean_name。

    Returns:
        实际更新的行数。
    """
    cat = (category or "").strip()
    if not cat:
        return 0

    db.execute_and_commit(
        f"""
        UPDATE {_TABLE}
        SET
            clean_name = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE category = ? AND is_manual = 0
        """,
        (
            val(clean_name),
            cat,
        ),
    )
    changed = db.query("SELECT changes() AS n")
    try:
        num = int((changed[0]["n"] if changed else 0) or 0)
    except (TypeError, ValueError, KeyError):
        num = 0
    return num
