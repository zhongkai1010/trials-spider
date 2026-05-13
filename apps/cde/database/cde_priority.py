"""cde_priority 表: 优先审评公示按 prid_code 唯一 upsert.

列表 getPriorityApprovalList 与详情 getPriorityApprovalInfo 合并后入库.
"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _scalar_str(value: Any) -> str:
    """标量转非空字符串, 否则返回空串."""
    if value is None:
        return ""
    s = str(value).strip()
    return s


def merge_priority_list_and_detail(
    list_record: Dict[str, Any],
    detail_response: Dict[str, Any],
) -> Dict[str, Any]:
    """合并列表单条与详情接口顶层 JSON, 详情 ``data`` 中非空字段覆盖列表同名字段.

    列表字段见 getPriorityApprovalList ``data.records`` 元素; 详情为 getPriorityApprovalInfo 响应,
    业务字段在 ``data`` 对象内 (如 ``instruction``, ``noticeReason``, ``paid``, ``dosecn``, ``formcn``,
    ``createdate``).

    Args:
        list_record: 列表 ``records`` 中单条 dict.
        detail_response: 详情 ``response.json()`` 顶层 dict (含 ``code``, ``data``).

    Returns:
        合并后的单条 dict, 键名保持接口原样 (camelCase), 供 ``_row_from_priority_record`` 使用.
    """
    merged: Dict[str, Any] = dict(list_record)
    body = detail_response.get("data")
    if not isinstance(body, dict):
        return merged
    for key, raw in body.items():
        if raw is None:
            continue
        if isinstance(raw, str) and not raw.strip():
            continue
        merged[key] = raw
    return merged


def _notice_type_label(raw: Any) -> str:
    """将 ``noticeType`` 整数码转为公示状态文案."""
    try:
        i = int(raw)
    except (TypeError, ValueError):
        return _scalar_str(raw)
    mapping = {0: "作废", 1: "待纳入", 2: "已纳入", 3: "终止程序"}
    return mapping.get(i, str(i))


def _build_reason(merged: Dict[str, Any]) -> str:
    """由列表 ``endNoticeDate`` 与详情 ``noticeReason`` 拼 ``reason`` 列."""
    parts: list[str] = []
    end_notice = _scalar_str(merged.get("endNoticeDate"))
    if end_notice:
        parts.append(f"公示截止:{end_notice}")
    notice_reason = _scalar_str(merged.get("noticeReason"))
    if notice_reason:
        parts.append(notice_reason)
    return " ".join(parts).strip()


def _row_from_priority_record(record: Dict[str, Any], *, is_sync: int) -> tuple[Any, ...] | None:
    """将合并后的单条 dict 转为 ``cde_priority`` 插入元组, 键名与 CDE 接口一致.

    列表 ``records`` 项含: ``acceptid``, ``drgnamecn``, ``company``, ``createdate`` (承办, 有则出现),
    ``noticeDate``, ``noticeType``, ``endNoticeDate``, ``applyDate``, ``acceptidCODE``, ``paidCODE``,
    ``pridCODE``, ``rareDiseaseDrug`` 等.
    详情 ``data`` 可补充或覆盖: ``createdate``, ``dosecn`` (剂型), ``formcn`` (规格), ``instruction``,
    ``noticeReason``, ``paid``, 以及与列表同名的日期与主体字段.

    Args:
        record: ``merge_priority_list_and_detail`` 的输出.
        is_sync: 写入 ``is_sync`` 列, 非 1 则写 0.

    Returns:
        与 ``INSERT`` 列顺序一致的元组; 无有效 ``pridCODE`` 时返回 ``None``.
    """
    prid_code = _scalar_str(record.get("pridCODE"))
    if not prid_code:
        return None

    paid_code_hex = _scalar_str(record.get("paidCODE"))
    paid_raw = record.get("paid")
    paid_code = paid_code_hex or (_scalar_str(paid_raw) if paid_raw is not None else "")

    accept_id = _scalar_str(record.get("acceptid"))
    drug_name = _scalar_str(record.get("drgnamecn"))
    registrant = _scalar_str(record.get("company"))
    acceptance_date = _scalar_str(record.get("createdate"))
    application_date = _scalar_str(record.get("applyDate"))
    publicity_date = _scalar_str(record.get("noticeDate"))
    status = _notice_type_label(record.get("noticeType"))
    is_rare = _scalar_str(record.get("rareDiseaseDrug"))
    dosage_form = _scalar_str(record.get("dosecn"))
    specification = _scalar_str(record.get("formcn"))
    indication = _scalar_str(record.get("instruction"))
    reason = _build_reason(record)
    acceptid_code = _scalar_str(record.get("acceptidCODE"))

    return (
        accept_id,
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


def upsert_cde_priority_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """按 ``prid_code`` 批量插入或更新优先审评记录.

    Args:
        db: 数据库客户端.
        records: 每条为列表与详情合并后的 dict, 见 ``merge_priority_list_and_detail``.
        is_sync: 写入 ``is_sync`` 列, 默认 0.

    Returns:
        ``(written, skipped)``：skipped 为无 ``pridCODE`` 的条数.
    """
    written, skipped = 0, 0

    def _op() -> None:
        nonlocal written, skipped
        written, skipped = 0, 0
        for record in records:
            row = _row_from_priority_record(record, is_sync=is_sync)
            if row is None:
                skipped += 1
                continue
            db.execute(
                "INSERT INTO cde_priority ("
                "accept_id, drug_name, registrant, acceptance_date, application_date, publicity_date, "
                "status, is_rare_disease, dosage_form, specification, indication, reason, "
                "paid_code, prid_code, acceptid_code, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(prid_code) DO UPDATE SET "
                "accept_id = excluded.accept_id, "
                "drug_name = excluded.drug_name, "
                "registrant = excluded.registrant, "
                "acceptance_date = excluded.acceptance_date, "
                "application_date = excluded.application_date, "
                "publicity_date = excluded.publicity_date, "
                "status = excluded.status, "
                "is_rare_disease = excluded.is_rare_disease, "
                "dosage_form = excluded.dosage_form, "
                "specification = excluded.specification, "
                "indication = excluded.indication, "
                "reason = excluded.reason, "
                "paid_code = excluded.paid_code, "
                "acceptid_code = excluded.acceptid_code, "
                "is_sync = excluded.is_sync, "
                "updated_at = CURRENT_TIMESTAMP",
                row,
            )
            written += 1 if db.cursor.rowcount > 0 else 0
        db.commit()

    retry_on_database_lock(_op, "upsert_cde_priority_batch")
    return written, skipped
