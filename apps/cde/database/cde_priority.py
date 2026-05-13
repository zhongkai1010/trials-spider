"""cde_priority 表：优先审评公示列表写入，prid_code 已存在则跳过。"""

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


def _notice_type_label(raw: Any) -> str:
    """将列表接口 ``noticeType`` 转为可读状态文案。"""
    try:
        i = int(raw)
    except (TypeError, ValueError):
        return str(raw or "").strip()
    mapping = {0: "作废", 1: "待纳入", 2: "已纳入", 3: "终止程序"}
    return mapping.get(i, str(i))


def _row_from_priority_record(record: Dict[str, Any], *, is_sync: int) -> tuple[Any, ...] | None:
    """从 getPriorityApprovalList 单条 record 组装插入元组。

    Args:
        record: ``data.records`` 中单条对象（字段随 tab 略有差异，做多键兼容）。
        is_sync: 是否同步标记。

    Returns:
        与 ``INSERT`` 列顺序一致的元组；``paid_code`` 与 ``prid_code`` 均为空时返回 ``None``。
    """
    paid_code = _first_str(record, ("paidCODE", "paid_code", "paidCode"))
    prid_code = _first_str(record, ("pridCODE", "prid_code", "pridCode"))
    if not paid_code or not prid_code:
        return None

    acceptance_number = _first_str(record, ("acceptid", "acceptId", "ACCEPTID", "acceptance_number"))

    drug_name = _first_str(record, ("drgnamecn", "drugName", "drug_name"))
    registrant = _first_str(record, ("company", "companys", "registrant", "applicant"))

    acceptance_date = _first_str(
        record,
        ("createdate", "createDate", "acceptance_date"),
    )
    application_date = _first_str(record, ("applyDate", "applydate", "application_date"))
    publicity_date = _first_str(record, ("noticeDate", "noticedate", "publicity_date"))
    end_notice = _first_str(record, ("endNoticeDate", "endnoticedate", "publicity_deadline"))
    reason_extra = _first_str(record, ("reason", "priorityReason", "priority_reason"))
    reason_parts: list[str] = []
    if end_notice:
        reason_parts.append(f"公示截止:{end_notice}")
    if reason_extra:
        reason_parts.append(reason_extra)
    reason = " ".join(reason_parts).strip()

    notice_raw = record.get("noticeType")
    if notice_raw is not None and str(notice_raw).strip() != "":
        status = _notice_type_label(notice_raw)
    else:
        status = _first_str(record, ("status", "currstate", "noticeStatus"))

    is_rare = _first_str(record, ("rareDiseaseDrug", "rare_disease_drug", "is_rare_disease"))
    dosage_form = _first_str(record, ("dosageForm", "dosage_form", "drugtype", "drugType"))
    specification = _first_str(record, ("specification", "strength", "spec", "规格"))
    indication = _first_str(record, ("indication", "适应症"))

    acceptid_code = _first_str(record, ("acceptidCODE", "acceptidcode", "acceptid_code"))

    return (
        acceptance_number,
        drug_name,
        registrant,
        acceptance_date,
        application_date,
        publicity_date,
        status,
        is_rare,
        dosage_form,
        specification,
        indication,
        reason,
        paid_code,
        prid_code,
        acceptid_code,
        1 if int(is_sync) == 1 else 0,
    )


def insert_cde_priority_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """批量插入优先审评列表记录；prid_code 已存在则跳过。

    Args:
        db: 数据库客户端。
        records: ``getPriorityApprovalList`` 返回的 ``records`` 列表。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(inserted, skipped)``。
    """
    inserted, skipped = 0, 0

    def _op() -> None:
        nonlocal inserted, skipped
        inserted, skipped = 0, 0
        for record in records:
            row = _row_from_priority_record(record, is_sync=is_sync)
            if row is None:
                continue
            db.execute(
                "INSERT INTO cde_priority ("
                "acceptance_number, drug_name, registrant, acceptance_date, application_date, publicity_date, "
                "status, is_rare_disease, dosage_form, specification, indication, reason, "
                "paid_code, prid_code, acceptid_code, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(prid_code) DO NOTHING",
                row,
            )
            inserted += 1 if db.cursor.rowcount > 0 else 0
            skipped += 1 if db.cursor.rowcount == 0 else 0
        db.commit()

    retry_on_database_lock(_op, "insert_cde_priority_batch")
    return inserted, skipped
