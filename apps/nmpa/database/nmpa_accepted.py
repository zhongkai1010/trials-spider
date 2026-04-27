"""nmpa_accepted 表：受理品种数据新增，acceptance_number 相同则跳过（ON CONFLICT）。"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock

_SQL = """
INSERT INTO nmpa_accepted (
    acceptance_number, drug_name, drug_type, application_type,
    registration_class, company_name, acceptance_date, is_sync
 ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(acceptance_number) DO NOTHING
"""


def _extract_row(record: Dict[str, Any], *, is_sync: int = 0) -> tuple | None:
    """从 record 提取 (acceptance_number, ...) 元组，空 acceptance_number 返回 None。"""
    acceptance_number = (record.get("acceptid") or "").strip()
    if not acceptance_number:
        return None
    return (
        acceptance_number,
        (record.get("drgnamecn") or "").strip(),
        (record.get("drugtype") or "").strip(),
        (record.get("applytype") or "").strip(),
        (record.get("registerkind") or "").strip(),
        (record.get("companys") or "").strip(),
        (record.get("createdate") or "").strip(),
        1 if int(is_sync) == 1 else 0,
    )


def insert_nmpa_accepted(db: SQLiteClient, record: Dict[str, Any], *, is_sync: int = 0) -> Tuple[int, int]:
    """插入一条受理品种记录，acceptance_number 已存在则跳过。

    Args:
        db: 数据库连接
        record: API 返回的 record 字典，字段：acceptid, drgnamecn, drugtype, applytype,
                registerkind, companys, createdate

    Returns:
        (inserted, skipped): 1,0 表示新增成功，0,1 表示跳过（已存在）
    """
    row = _extract_row(record, is_sync=is_sync)
    if row is None:
        return 0, 0

    def _op() -> None:
        db.execute(_SQL, row)
        db.commit()

    retry_on_database_lock(_op, "insert_nmpa_accepted")
    rows = db.cursor.rowcount
    return (1, 0) if rows > 0 else (0, 1)


def insert_nmpa_accepted_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """批量插入受理品种记录，acceptance_number 已存在则跳过。整页一次性提交。

    Args:
        db: 数据库连接
        records: API 返回的 record 列表

    Returns:
        (inserted, skipped)
    """
    inserted, skipped = 0, 0

    def _op() -> None:
        nonlocal inserted, skipped
        inserted, skipped = 0, 0
        for record in records:
            row = _extract_row(record, is_sync=is_sync)
            if row is None:
                continue
            db.execute(_SQL, row)
            inserted += 1 if db.cursor.rowcount > 0 else 0
            skipped += 1 if db.cursor.rowcount == 0 else 0
        db.commit()

    retry_on_database_lock(_op, "insert_nmpa_accepted_batch")
    return inserted, skipped
