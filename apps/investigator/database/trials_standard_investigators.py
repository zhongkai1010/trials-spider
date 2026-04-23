"""trials_standard_investigators 表: 查询与写入."""

from __future__ import annotations

from typing import Optional

from common.database import SQLiteClient
from common.str_utils import val

_TABLE = "trials_standard_investigators"


def name_exists(db: SQLiteClient, *, name: str, institution_name: str) -> bool:
    """检查 (name, institution_name) 是否已存在."""
    n = (name or "").strip()
    ins = (institution_name or "").strip()
    if not n:
        return False
    rows = db.query(
        f"SELECT 1 FROM {_TABLE} WHERE name = ? AND institution_name = ? LIMIT 1",
        (n, val(ins)),
    )
    return bool(rows)


def upsert_standard_investigator(
    db: SQLiteClient,
    *,
    name: str,
    institution_name: Optional[str] = None,
    clean_name: Optional[str] = None,
    institution_clean_name: Optional[str] = None,
    degree: Optional[str] = None,
    title: Optional[str] = None,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    specialty_name: Optional[str] = None,
    aliases: Optional[str] = None,
    country: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
    address: Optional[str] = None,
    is_manual: int = 0,
) -> str:
    """按 (name, institution_name) upsert 标准研究者.

    Returns:
        "inserted" | "updated" | "skipped"
    """
    n = (name or "").strip()
    ins = (institution_name or "").strip()
    if not n:
        return "skipped"

    existed = name_exists(db, name=n, institution_name=ins)
    db.execute_and_commit(
        f"""
        INSERT INTO {_TABLE} (
            name, clean_name, institution_name, institution_clean_name,
            degree, title, phone, email, specialty_name,
            aliases, country, province, city, district, address,
            is_manual, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(name, institution_name) DO UPDATE SET
            clean_name = excluded.clean_name,
            institution_clean_name = excluded.institution_clean_name,
            degree = excluded.degree,
            title = excluded.title,
            phone = excluded.phone,
            email = excluded.email,
            specialty_name = excluded.specialty_name,
            aliases = excluded.aliases,
            country = excluded.country,
            province = excluded.province,
            city = excluded.city,
            district = excluded.district,
            address = excluded.address,
            updated_at = CURRENT_TIMESTAMP
        WHERE {_TABLE}.is_manual = 0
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
            val(aliases),
            val(country),
            val(province),
            val(city),
            val(district),
            val(address),
            1 if int(is_manual) == 1 else 0,
        ),
    )
    rows = db.query("SELECT changes() AS n")
    changes = (rows[0]["n"] if rows else 0) or 0
    if changes == 0:
        return "skipped"
    return "updated" if existed else "inserted"


def get_by_name_and_institution(
    db: SQLiteClient,
    *,
    name: str,
    institution_name: str,
) -> Optional[dict]:
    """按 (name, institution_name) 查询一条标准研究者."""
    n = (name or "").strip()
    ins = (institution_name or "").strip()
    if not n:
        return None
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
            aliases,
            country,
            province,
            city,
            district,
            address,
            is_manual
        FROM {_TABLE}
        WHERE name = ? AND institution_name = ?
        LIMIT 1
        """,
        (n, val(ins)),
    )
    return rows[0] if rows else None


def fetch_all_standard_investigators(db: SQLiteClient) -> list[dict]:
    """获取 trials_standard_investigators 全量记录."""
    return db.query(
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
            aliases,
            country,
            province,
            city,
            district,
            address,
            is_manual
        FROM {_TABLE}
        ORDER BY id
        """
    )
