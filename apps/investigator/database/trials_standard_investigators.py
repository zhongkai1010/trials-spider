"""trials_standard_investigators 表: 查询与写入."""

from __future__ import annotations

from typing import Optional

from common.database import SQLiteClient
from common.str_utils import val

_TABLE = "trials_standard_investigators"


def fetch_cfdi_group_sample(
    read_db: SQLiteClient,
    *,
    limit: int = 5,
) -> list[dict]:
    """读取 cfdi_investigators 分组样例数据。"""
    return read_db.query(
        """
        SELECT
          institution_name,
          principal_investigator,
          COUNT(*) AS total
        FROM cfdi_investigators
        GROUP BY
          institution_name,
          principal_investigator
        ORDER BY total DESC
        LIMIT ?
        """,
        (max(1, int(limit)),),
    )


def count_cfdi_groups(read_db: SQLiteClient) -> int:
    """统计 cfdi_investigators 有效分组数量。"""
    rows = read_db.query(
        """
        SELECT COUNT(*) AS count
        FROM (
          SELECT 1
          FROM cfdi_investigators
          WHERE TRIM(COALESCE(institution_name, '')) != ''
            AND TRIM(COALESCE(principal_investigator, '')) != ''
          GROUP BY institution_name, principal_investigator
        ) t
        """
    )
    if not rows:
        return 0
    try:
        return int(rows[0]["count"] or 0)
    except (TypeError, ValueError, KeyError):
        return 0


def fetch_cfdi_groups_range(
    read_db: SQLiteClient,
    *,
    offset: int,
    limit: int,
) -> list[dict]:
    """分页读取 cfdi_investigators 分组数据。"""
    return read_db.query(
        """
        SELECT
          institution_name,
          principal_investigator,
          GROUP_CONCAT(DISTINCT specialty_name) AS specialty_names
        FROM cfdi_investigators
        WHERE TRIM(COALESCE(institution_name, '')) != ''
          AND TRIM(COALESCE(principal_investigator, '')) != ''
        GROUP BY
          institution_name,
          principal_investigator
        ORDER BY COUNT(*) DESC
        LIMIT ? OFFSET ?
        """,
        (max(0, int(limit)), max(0, int(offset))),
    )


def exists_by_name_and_institution(
    db: SQLiteClient,
    *,
    name: str,
    institution_name: str,
) -> bool:
    """检查标准研究者是否已存在。"""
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
    institution_name: str,
    clean_name: Optional[str] = None,
    institution_clean_name: Optional[str] = None,
    specialty_name: Optional[str] = None,
    is_manual: int = 0,
) -> str:
    """按 (name, institution_name) upsert 标准研究者。

    Returns:
        inserted | updated | skipped
    """
    n = (name or "").strip()
    ins = (institution_name or "").strip()
    if not n:
        return "skipped"

    existed = exists_by_name_and_institution(db, name=n, institution_name=ins)
    db.execute_and_commit(
        f"""
        INSERT INTO {_TABLE} (
            name,
            clean_name,
            institution_name,
            institution_clean_name,
            specialty_name,
            is_manual,
            updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(name, institution_name) DO UPDATE SET
            clean_name = excluded.clean_name,
            institution_clean_name = excluded.institution_clean_name,
            specialty_name = excluded.specialty_name,
            updated_at = CURRENT_TIMESTAMP
        WHERE {_TABLE}.is_manual = 0
        """,
        (
            n,
            val(clean_name),
            val(ins),
            val(institution_clean_name),
            val(specialty_name),
            1 if int(is_manual) == 1 else 0,
        ),
    )
    rows = db.query("SELECT changes() AS n")
    changes = (rows[0]["n"] if rows else 0) or 0
    if changes == 0:
        return "skipped"
    return "updated" if existed else "inserted"
