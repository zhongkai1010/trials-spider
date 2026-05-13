"""cde_review_direct 表：直接行政审批任务公示按 accept_id 唯一 upsert。"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _row_from_approval_record(
    record: Dict[str, Any],
    *,
    publicity_type: str,
    is_sync: int,
) -> tuple[Any, ...] | None:
    """从 getApprovalList 单条 record 组装写入元组；受理号为空则跳过。

    Args:
        record: 接口 ``records`` 中单条对象（含 ``acceptid``、``drgnamecn`` 等）。
        publicity_type: 公示类型展示文案（splxtypeApp 当前选项）。
        is_sync: 是否已同步标记。

    Returns:
        与 ``INSERT`` 列顺序一致的元组；无效时返回 ``None``。
    """
    accept_id = (record.get("acceptid") or "").strip()
    if not accept_id:
        return None
    return (
        accept_id,
        (record.get("drgnamecn") or "").strip(),
        (record.get("drugtype") or "").strip(),
        (record.get("createdate") or "").strip(),
        publicity_type,
        1 if int(is_sync) == 1 else 0,
    )


def upsert_cde_review_direct_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    publicity_type: str,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """按 ``accept_id`` 批量插入或更新直接行政审批公示记录。

    Args:
        db: 数据库客户端。
        records: ``getApprovalList`` 返回的 ``records`` 列表。
        publicity_type: 当前 splxtypeApp 公示类型展示文案。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(written, skipped)``。
    """
    written, skipped = 0, 0

    def _op() -> None:
        nonlocal written, skipped
        written, skipped = 0, 0
        for record in records:
            row = _row_from_approval_record(record, publicity_type=publicity_type, is_sync=is_sync)
            if row is None:
                skipped += 1
                continue
            db.execute(
                "INSERT INTO cde_review_direct ("
                "accept_id, drug_name, drug_type, acceptance_date, publicity_type, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(accept_id) DO UPDATE SET "
                "drug_name = excluded.drug_name, "
                "drug_type = excluded.drug_type, "
                "acceptance_date = excluded.acceptance_date, "
                "publicity_type = excluded.publicity_type, "
                "is_sync = excluded.is_sync, "
                "updated_at = CURRENT_TIMESTAMP",
                row,
            )
            written += 1 if db.cursor.rowcount > 0 else 0
        db.commit()

    retry_on_database_lock(_op, "upsert_cde_review_direct_batch")
    return written, skipped
