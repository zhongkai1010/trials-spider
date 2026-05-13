"""cde_breakthrough 表：突破性治疗公示列表写入，(bcaid_code, bcnid_code) 已存在则跳过。"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _first_str(record: Dict[str, Any], keys: tuple[str, ...]) -> str:
    """按候选键顺序取第一个非空字符串。"""
    for key in keys:
        raw = record.get(key)
        if raw is None:
            continue
        s = str(raw).strip()
        if s:
            return s
    return ""


def _row_from_breakthrough_record(record: Dict[str, Any], *, is_sync: int) -> tuple[Any, ...] | None:
    """从 getBreakthroughCureList 单条 record 组装插入元组。

    Args:
        record: ``data.records`` 中单条对象。
        is_sync: 是否同步标记。

    Returns:
        与 ``INSERT`` 列顺序一致的元组；``bcaid_code`` 与 ``bcnid_code`` 均为空时返回 ``None``。
    """
    bcaid_code = _first_str(record, ("bcaidCODE", "bcaid_code", "bcaIdCODE", "BCAIDCODE", "bcaid"))
    bcnid_code = _first_str(record, ("bcnidCODE", "bcnid_code", "bcnIdCODE", "BCNIDCODE", "bcnid"))
    if not bcaid_code or not bcnid_code:
        return None

    acceptance_number = _first_str(record, ("acceptid", "acceptId", "ACCEPTID", "acceptance_number"))
    drug_name = _first_str(record, ("drgnamecn", "drugName", "drug_name"))
    registrant = _first_str(record, ("company", "companys", "registrant", "applicant"))
    application_date = _first_str(record, ("applyDate", "applydate", "application_date"))
    publicity_date = _first_str(record, ("noticeDate", "noticedate", "publicity_date"))
    publicity_deadline = _first_str(record, ("endNoticeDate", "endnoticedate", "publicity_deadline"))
    is_rare_disease = _first_str(record, ("rareDiseaseDrug", "rare_disease_drug", "is_rare_disease"))
    indication = _first_str(record, ("indication", "适应症"))
    reason = _first_str(record, ("reason", "拟纳入理由", "priorityReason"))
    acceptid_code = _first_str(record, ("acceptidCODE", "acceptidcode", "acceptid_code"))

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
    """批量插入突破性治疗列表记录；(bcaid_code, bcnid_code) 已存在则跳过。

    Args:
        db: 数据库客户端。
        records: ``getBreakthroughCureList`` 返回的 ``records`` 列表。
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
                "ON CONFLICT(bcaid_code, bcnid_code) DO NOTHING",
                row,
            )
            inserted += 1 if db.cursor.rowcount > 0 else 0
            skipped += 1 if db.cursor.rowcount == 0 else 0
        db.commit()

    retry_on_database_lock(_op, "insert_cde_breakthrough_batch")
    return inserted, skipped
