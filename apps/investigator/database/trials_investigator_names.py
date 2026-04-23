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
            is_manual
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
        ),
    )
    changed = db.query("SELECT changes() AS n")
    num = int((changed[0]["n"] if changed else 0) or 0)
    if num == 0:
        return "skipped"
    return "updated" if existed else "inserted"
