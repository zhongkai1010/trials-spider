"""cde_accept 表：受理品种数据新增，acceptid_code（API acceptidCODE）相同则跳过（ON CONFLICT）。"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _acceptid_code_from_record(record: Dict[str, Any]) -> str | None:
    """从 record 读取 acceptidCODE（兼容大小写），空则返回 None。"""
    raw = record.get("acceptidCODE")
    if raw is None:
        raw = record.get("acceptidcode")
    s = (raw if raw is not None else "").strip()
    return s or None


def _extract_row(record: Dict[str, Any], *, is_sync: int = 0) -> tuple | None:
    """从 record 提取插入元组；受理号或 acceptid_code 缺失时返回 None。

    Args:
        record: API 返回的单条 record。
        is_sync: 是否同步标记，写入 is_sync。

    Returns:
        可插入元组，或无效时 None。
    """
    acceptance_number = (record.get("acceptid") or "").strip()
    acceptid_code = _acceptid_code_from_record(record)
    if not acceptance_number or not acceptid_code:
        return None
    return (
        acceptid_code,
        acceptance_number,
        (record.get("drgnamecn") or "").strip(),
        (record.get("drugtype") or "").strip(),
        (record.get("applytype") or "").strip(),
        (record.get("registerkind") or "").strip(),
        (record.get("companys") or "").strip(),
        (record.get("createdate") or "").strip(),
        1 if int(is_sync) == 1 else 0,
    )


def insert_cde_accept_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """批量插入受理品种记录，acceptid_code 已存在则跳过，整页一次性提交。

    Args:
        db: 数据库连接。
        records: API 返回的 record 列表（含 acceptid、acceptidCODE 等）。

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
            db.execute(
                "INSERT INTO cde_accept ("
                "acceptid_code, acceptance_number, drug_name, drug_type, application_type, "
                "registration_class, company_name, acceptance_date, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(acceptid_code) DO NOTHING",
                row,
            )
            inserted += 1 if db.cursor.rowcount > 0 else 0
            skipped += 1 if db.cursor.rowcount == 0 else 0
        db.commit()

    retry_on_database_lock(_op, "insert_cde_accept_batch")
    return inserted, skipped
