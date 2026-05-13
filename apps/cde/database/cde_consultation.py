"""cde_communication 表：沟通交流任务公示按 application_number 唯一 upsert。"""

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


def _row_from_communication_record(record: Dict[str, Any], *, is_sync: int) -> tuple[Any, ...] | None:
    """将 ``/main/xxgk/getCommunicationList`` 响应里 ``data.records`` 的一条转为 ``cde_communication`` 写入行。

    站点当前列表项字段为：``subcode``、``companyName``、``appType``、``receiveTime``、``nowstate``、
    ``nidCode``（可为 null）。其中 ``nidCode`` 本表无对应列，不写入。

    映射关系：``subcode`` → ``application_number``；``companyName`` → ``applicant_unit``；
    ``appType`` → ``meeting_type``（按字符串存，如 ``"1"``）；``receiveTime`` → ``received_time``；
    ``nowstate`` → ``current_status``；``is_sync`` 由参数给出（非 1 则写 0）。

    若 ``subcode`` 缺失或去空白后为空，返回 ``None``，调用方跳过写入。

    Args:
        record: 单条 record 字典。
        is_sync: 写入 ``is_sync`` 列；仅 ``1`` 写 1，其余写 0。

    Returns:
        与 ``INSERT INTO cde_communication (...)`` 列顺序一致的六元组；无有效 ``subcode`` 时为 ``None``。
    """
    application_number = _first_str(record, ("subcode",))
    if not application_number:
        return None

    applicant_unit = _first_str(record, ("companyName",))
    meeting_type = _first_str(record, ("appType",))
    received_time = _first_str(record, ("receiveTime",))
    current_status = _first_str(record, ("nowstate",))

    return (
        application_number,
        applicant_unit,
        meeting_type,
        received_time,
        current_status,
        1 if int(is_sync) == 1 else 0,
    )


def upsert_cde_consultation_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """按 ``application_number`` 批量插入或更新沟通交流记录。

    Args:
        db: 数据库客户端。
        records: 接口 ``data.records`` 列表（元素字段见 ``_row_from_communication_record`` 文档）。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(written, skipped)``：skipped 为无有效申请编号的条数。
    """
    written, skipped = 0, 0

    def _op() -> None:
        nonlocal written, skipped
        written, skipped = 0, 0
        for record in records:
            row = _row_from_communication_record(record, is_sync=is_sync)
            if row is None:
                skipped += 1
                continue
            db.execute(
                "INSERT INTO cde_communication ("
                "application_number, applicant_unit, meeting_type, received_time, current_status, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(application_number) DO UPDATE SET "
                "applicant_unit = excluded.applicant_unit, "
                "meeting_type = excluded.meeting_type, "
                "received_time = excluded.received_time, "
                "current_status = excluded.current_status, "
                "is_sync = excluded.is_sync, "
                "updated_at = CURRENT_TIMESTAMP",
                row,
            )
            written += 1 if db.cursor.rowcount > 0 else 0
        db.commit()

    retry_on_database_lock(_op, "upsert_cde_consultation_batch")
    return written, skipped
