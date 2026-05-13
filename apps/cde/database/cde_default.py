"""cde_default 表：临床试验默示许可按 nid_code 唯一 upsert。"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _row_from_clinical_record(record: Dict[str, Any], *, is_sync: int) -> tuple[Any, ...] | None:
    """从 getCliniCalList 单条 record 组装写入元组。

    字段名以 CDE 接口为准：``acceptid``、``drgnamecn``、``companys``、``lcmsxkIndication``、
    ``lcmsxkRegisterkind``、``nidCODE``。

    Args:
        record: ``data.records`` 中单条对象。
        is_sync: 是否同步标记。

    Returns:
        与 ``INSERT`` 列顺序一致的元组；受理号 ``acceptid`` 或 ``nidCODE`` 为空时返回 ``None``。
    """
    accept_id = str(record.get("acceptid") or "").strip()
    if not accept_id:
        return None

    drug_name = str(record.get("drgnamecn") or "").strip()
    applicant_name = str(record.get("companys") or "").strip()
    indication = str(record.get("lcmsxkIndication") or "").strip()
    registration_class = str(record.get("lcmsxkRegisterkind") or "").strip()
    nid_code = str(record.get("nidCODE") or "").strip()
    if not nid_code:
        return None

    return (
        accept_id,
        drug_name,
        applicant_name,
        indication,
        registration_class,
        nid_code,
        1 if int(is_sync) == 1 else 0,
    )


def upsert_cde_default_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """按 ``nid_code`` 批量插入或更新默示许可列表记录。

    Args:
        db: 数据库客户端。
        records: ``getCliniCalList`` 返回的 ``records`` 列表。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(written, skipped)``。
    """
    written, skipped = 0, 0

    def _op() -> None:
        nonlocal written, skipped
        written, skipped = 0, 0
        for record in records:
            row = _row_from_clinical_record(record, is_sync=is_sync)
            if row is None:
                skipped += 1
                continue
            db.execute(
                "INSERT INTO cde_default ("
                "accept_id, drug_name, applicant_name, indication, registration_class, nid_code, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(nid_code) DO UPDATE SET "
                "accept_id = excluded.accept_id, "
                "drug_name = excluded.drug_name, "
                "applicant_name = excluded.applicant_name, "
                "indication = excluded.indication, "
                "registration_class = excluded.registration_class, "
                "is_sync = excluded.is_sync, "
                "updated_at = CURRENT_TIMESTAMP",
                row,
            )
            written += 1 if db.cursor.rowcount > 0 else 0
        db.commit()

    retry_on_database_lock(_op, "upsert_cde_default_batch")
    return written, skipped
