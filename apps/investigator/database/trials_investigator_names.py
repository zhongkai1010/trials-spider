"""trials_investigator_names 表: 查询、统计与 upsert."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from common.database import SQLiteClient
from common.str_utils import val

_TABLE = "trials_investigator_names"


def count_all_names(db: SQLiteClient) -> int:
    """统计 trials_investigator_names 总记录数."""
    rows = db.query(f"SELECT COUNT(*) AS count FROM {_TABLE}")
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
    """分页查询研究者记录（仅 is_manual=0）."""
    rows = db.query(
        f"""
        SELECT
            id,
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
            created_at,
            updated_at
        FROM {_TABLE}
        WHERE is_manual = 0
        ORDER BY id
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    )
    return rows if rows else []


def update_name_clean_name(
    db: SQLiteClient,
    record_id: int,
    clean_name: str,
) -> None:
    """按 id 更新 clean_name."""
    db.execute_and_commit(
        f"""
        UPDATE {_TABLE}
        SET clean_name = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (clean_name, record_id),
    )


def update_name_clean_name_and_manual(
    db: SQLiteClient,
    record_id: int,
    clean_name: str,
    is_manual: int = 1,
) -> None:
    """按 id 更新 clean_name 和 is_manual."""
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


def upsert_trials_investigator_name(
    db: SQLiteClient,
    *,
    name: str,
    institution_name: Optional[str],
    source: str,
    third_party_id: str,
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
) -> bool:
    """按 (name, institution_name, source, third_party_id) upsert 研究者记录.

    规则:
    - 已存在且 is_manual=1 时，不覆盖字段。
    - 已存在且 is_manual=0 时，用非空新值覆盖旧值。
    """
    n = (name or "").strip()
    src = (source or "").strip()
    third_id = (third_party_id or "").strip()
    if not n or not src or not third_id:
        return False

    db.execute_and_commit(
        f"""
        INSERT INTO {_TABLE} (
            name, clean_name, institution_name, institution_clean_name,
            degree, title, phone, email, specialty_name,
            category, source, third_party_id,
            country, province, city, district, address,
            is_manual
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(name, institution_name, source, third_party_id) DO UPDATE SET
            clean_name = CASE
                WHEN is_manual = 1 THEN clean_name
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.clean_name, '')), ''), clean_name)
            END,
            institution_clean_name = CASE
                WHEN is_manual = 1 THEN institution_clean_name
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.institution_clean_name, '')), ''), institution_clean_name)
            END,
            degree = CASE
                WHEN is_manual = 1 THEN degree
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.degree, '')), ''), degree)
            END,
            title = CASE
                WHEN is_manual = 1 THEN title
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.title, '')), ''), title)
            END,
            phone = CASE
                WHEN is_manual = 1 THEN phone
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.phone, '')), ''), phone)
            END,
            email = CASE
                WHEN is_manual = 1 THEN email
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.email, '')), ''), email)
            END,
            specialty_name = CASE
                WHEN is_manual = 1 THEN specialty_name
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.specialty_name, '')), ''), specialty_name)
            END,
            category = CASE
                WHEN is_manual = 1 THEN category
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.category, '')), ''), category)
            END,
            country = CASE
                WHEN is_manual = 1 THEN country
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.country, '')), ''), country)
            END,
            province = CASE
                WHEN is_manual = 1 THEN province
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.province, '')), ''), province)
            END,
            city = CASE
                WHEN is_manual = 1 THEN city
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.city, '')), ''), city)
            END,
            district = CASE
                WHEN is_manual = 1 THEN district
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.district, '')), ''), district)
            END,
            address = CASE
                WHEN is_manual = 1 THEN address
                ELSE COALESCE(NULLIF(TRIM(COALESCE(excluded.address, '')), ''), address)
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
        (
            n,
            val(clean_name),
            val(institution_name),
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
        ),
    )
    return True
