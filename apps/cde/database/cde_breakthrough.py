"""cde_breakthrough 表：突破性治疗公示写入，bcnid_code 已存在则跳过。"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _row_from_breakthrough_record(record: Dict[str, Any], *, is_sync: int) -> tuple[Any, ...] | None:
    """从合并后的单条字典组装插入元组（列表字段 + getBreakthroughInfo 的 ``data`` 覆盖同名键）。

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
    acceptance_number = str(record.get("acceptid") or "").strip()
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
        acceptance_number,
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


def insert_cde_breakthrough_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """批量插入突破性治疗记录（列表与详情合并后）；bcnid_code 已存在则跳过。

    Args:
        db: 数据库客户端。
        records: 每条为列表项与对应 ``getBreakthroughInfo`` 的 ``data`` 合并后的字典。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(inserted, skipped)``。
    """
    inserted, skipped = 0, 0

    def _op() -> None:
        nonlocal inserted, skipped
        inserted, skipped = 0, 0
        for record in records:
            row = _row_from_breakthrough_record(record, is_sync=is_sync)
            if row is None:
                continue
            db.execute(
                "INSERT INTO cde_breakthrough ("
                "acceptance_number, drug_name, registrant, application_date, publicity_date, publicity_deadline, "
                "is_rare_disease, indication, reason, acceptid_code, bcaid_code, bcnid_code, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(bcnid_code) DO NOTHING",
                row,
            )
            inserted += 1 if db.cursor.rowcount > 0 else 0
            skipped += 1 if db.cursor.rowcount == 0 else 0
        db.commit()

    retry_on_database_lock(_op, "insert_cde_breakthrough_batch")
    return inserted, skipped
