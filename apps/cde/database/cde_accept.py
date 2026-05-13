"""cde_accept 表：受理品种按 acceptid_code 唯一 upsert。"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _acceptid_code_from_record(record: Dict[str, Any]) -> str | None:
    """从 record 读取 ``acceptidCODE``；空则返回 None。"""
    s = str(record.get("acceptidCODE") or "").strip()
    return s or None


def _extract_row(record: Dict[str, Any], *, is_sync: int = 0) -> tuple | None:
    """从 record 提取写入元组；受理号或 acceptid_code 缺失时返回 None。

    Args:
        record: API 返回的单条 record。
        is_sync: 是否同步标记，写入 is_sync。

    Returns:
        可写入元组，或无效时 None。
    """
    accept_id = (record.get("acceptid") or "").strip()
    acceptid_code = _acceptid_code_from_record(record)
    if not accept_id or not acceptid_code:
        return None
    return (
        acceptid_code,
        accept_id,
        (record.get("drgnamecn") or "").strip(),
        (record.get("drugtype") or "").strip(),
        (record.get("applytype") or "").strip(),
        (record.get("registerkind") or "").strip(),
        (record.get("companys") or "").strip(),
        (record.get("createdate") or "").strip(),
        1 if int(is_sync) == 1 else 0,
    )


def upsert_cde_accept_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """按 ``acceptid_code`` 批量插入或更新受理品种记录，整页一次性提交。

    Args:
        db: 数据库连接。
        records: API 返回的 record 列表（含 acceptid、acceptidCODE 等）。

    Returns:
        ``(written, skipped)``：written 为成功写入（新增或更新）条数；skipped 为因缺键未执行条数。
    """
    written, skipped = 0, 0

    def _op() -> None:
        nonlocal written, skipped
        written, skipped = 0, 0
        for record in records:
            row = _extract_row(record, is_sync=is_sync)
            if row is None:
                skipped += 1
                continue
            db.execute(
                "INSERT INTO cde_accept ("
                "acceptid_code, accept_id, drug_name, drug_type, application_type, "
                "registration_class, company_name, acceptance_date, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(acceptid_code) DO UPDATE SET "
                "accept_id = excluded.accept_id, "
                "drug_name = excluded.drug_name, "
                "drug_type = excluded.drug_type, "
                "application_type = excluded.application_type, "
                "registration_class = excluded.registration_class, "
                "company_name = excluded.company_name, "
                "acceptance_date = excluded.acceptance_date, "
                "is_sync = excluded.is_sync, "
                "updated_at = CURRENT_TIMESTAMP",
                row,
            )
            written += 1 if db.cursor.rowcount > 0 else 0
        db.commit()

    retry_on_database_lock(_op, "upsert_cde_accept_batch")
    return written, skipped
