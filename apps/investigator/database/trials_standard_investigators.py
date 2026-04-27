"""trials_standard_investigators 表: 查询与写入."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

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
    country: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
    address: Optional[str] = None,
    is_manual: int = 0,
    is_sync: int = 0,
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
            country,
            province,
            city,
            district,
            address,
            is_manual,
            is_sync,
            updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(name, institution_name) DO UPDATE SET
            clean_name = excluded.clean_name,
            institution_clean_name = excluded.institution_clean_name,
            specialty_name = excluded.specialty_name,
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
            val(specialty_name),
            val(country),
            val(province),
            val(city),
            val(district),
            val(address),
            1 if int(is_manual) == 1 else 0,
            1 if int(is_sync) == 1 else 0,
        ),
    )
    rows = db.query("SELECT changes() AS n")
    changes = (rows[0]["n"] if rows else 0) or 0
    if changes == 0:
        return "skipped"
    return "updated" if existed else "inserted"


def count_all_for_institution_name_sync(db: SQLiteClient) -> int:
    """统计 trials_standard_investigators 总行数（机构名称同步 worker 用）。"""
    rows = db.query(f"SELECT COUNT(*) AS count FROM {_TABLE}")
    if not rows:
        return 0
    try:
        return int(rows[0]["count"] or 0)
    except (TypeError, ValueError, KeyError):
        return 0


def fetch_for_institution_name_sync_range(
    db: SQLiteClient,
    *,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """按 id 顺序分页读取 trials_standard_investigators（机构名称同步 worker 用）。

    Args:
        db: 主库客户端。
        offset: SQL OFFSET（从 0 起）。
        limit: SQL LIMIT。

    Returns:
        与 ``fetch_all_for_institution_name_sync`` 相同列结构的行列表。
    """
    rows = db.query(
        f"""
        SELECT
            id,
            name,
            clean_name,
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


def fetch_all_for_institution_name_sync(db: SQLiteClient) -> List[Dict[str, Any]]:
    """读取标准研究者全表，用于按机构名称与标准机构平铺索引同步行政区划等字段。

    Args:
        db: 主库客户端。

    Returns:
        含 id、name、clean_name、institution_name、institution_clean_name、country、province、
        city、district、address、is_manual 的行列表。
    """
    rows = db.query(
        f"""
        SELECT
            id,
            name,
            clean_name,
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
        """
    )
    return rows if rows else []


def update_investigator_institution_by_id(
    db: SQLiteClient,
    *,
    row_id: int,
    clean_name: Optional[str],
    institution_clean_name: Optional[str],
    country: Optional[str],
    province: Optional[str],
    city: Optional[str],
    district: Optional[str],
    address: Optional[str],
) -> bool:
    """按主键更新标准研究者的机构相关字段（仅 is_manual=0 时生效）。

    Args:
        db: 主库客户端。
        row_id: trials_standard_investigators.id。
        clean_name: 研究者规范名；与标准机构 clean_name 对齐时写入。
        institution_clean_name: 机构规范名。
        country, province, city, district, address: 行政区划与地址。

    Returns:
        是否实际更新了至少一行（changes()>0）。
    """
    db.execute_and_commit(
        f"""
        UPDATE {_TABLE}
        SET
            clean_name = ?,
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
            val(clean_name),
            val(institution_clean_name),
            val(country),
            val(province),
            val(city),
            val(district),
            val(address),
            int(row_id),
        ),
    )
    rows = db.query("SELECT changes() AS n")
    try:
        n = int((rows[0]["n"] if rows else 0) or 0)
    except (TypeError, ValueError, KeyError):
        n = 0
    return n > 0
