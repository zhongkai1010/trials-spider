"""cde_breakthrough 表：突破性治疗公示按 bcnid_code 唯一 upsert。"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _row_from_breakthrough_record(record: Dict[str, Any], *, is_sync: int) -> tuple[Any, ...] | None:
    """从合并后的单条字典组装写入元组（列表字段 + getBreakthroughInfo 的 ``data`` 覆盖同名键）。

    列表与详情接口字段名以 CDE 为准：``acceptid``、``drgnamecn``、``instruction``、``noticeReason`` 等。

    Args:
        record: 列表 ``records`` 一项与详情 ``data`` 合并后的对象。
        is_sync: 是否同步标记。

    Returns:
        与 ``INSERT`` 列顺序一致的元组；``bcnidCODE`` 为空时返回 ``None``。
    """
    bcnid_code = str(record.get("bcnidCODE") or "").strip()
    if not bcnid_code:
        return None

    bcaid_code = str(record.get("bcaidCODE") or "").strip()
    accept_id = str(record.get("acceptid") or "").strip()
    drug_name = str(record.get("drgnamecn") or "").strip()
    registrant = str(record.get("company") or "").strip()
    application_date = str(record.get("applyDate") or "").strip()
    publicity_date = str(record.get("noticeDate") or "").strip()
    publicity_deadline = str(record.get("endNoticeDate") or "").strip()
    is_rare_disease = str(record.get("rareDiseaseDrug") or "").strip()
    indication = str(record.get("instruction") or "").strip()
    reason = str(record.get("noticeReason") or "").strip()
    acceptid_code = str(record.get("acceptidCODE") or "").strip()

    return (
        accept_id,
        drug_name,
        registrant,
        application_date,
        publicity_date,
        publicity_deadline,
        is_rare_disease,
        indication,
        reason,
        acceptid_code,
        bcaid_code,
        bcnid_code,
        1 if int(is_sync) == 1 else 0,
    )


def upsert_cde_breakthrough_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """按 ``bcnid_code`` 批量插入或更新突破性治疗记录（列表与详情合并后）。

    Args:
        db: 数据库客户端。
        records: 每条为列表项与对应 ``getBreakthroughInfo`` 的 ``data`` 合并后的字典。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(written, skipped)``：written 为成功写入条数；skipped 为无效行数。
    """
    written, skipped = 0, 0

    def _op() -> None:
        nonlocal written, skipped
        written, skipped = 0, 0
        for record in records:
            row = _row_from_breakthrough_record(record, is_sync=is_sync)
            if row is None:
                skipped += 1
                continue
            db.execute(
                "INSERT INTO cde_breakthrough ("
                "accept_id, drug_name, registrant, application_date, publicity_date, publicity_deadline, "
                "is_rare_disease, indication, reason, acceptid_code, bcaid_code, bcnid_code, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(bcnid_code) DO UPDATE SET "
                "accept_id = excluded.accept_id, "
                "drug_name = excluded.drug_name, "
                "registrant = excluded.registrant, "
                "application_date = excluded.application_date, "
                "publicity_date = excluded.publicity_date, "
                "publicity_deadline = excluded.publicity_deadline, "
                "is_rare_disease = excluded.is_rare_disease, "
                "indication = excluded.indication, "
                "reason = excluded.reason, "
                "acceptid_code = excluded.acceptid_code, "
                "bcaid_code = excluded.bcaid_code, "
                "is_sync = excluded.is_sync, "
                "updated_at = CURRENT_TIMESTAMP",
                row,
            )
            written += 1 if db.cursor.rowcount > 0 else 0
        db.commit()

    retry_on_database_lock(_op, "upsert_cde_breakthrough_batch")
    return written, skipped
