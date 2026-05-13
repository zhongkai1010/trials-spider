"""cde_review_direct 表：直接行政审批任务公示写入，按受理号唯一去重。"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _row_from_approval_record(
    record: Dict[str, Any],
    *,
    publicity_type: str,
    is_sync: int,
) -> tuple[Any, ...] | None:
    """从 getApprovalList 单条 record 组装插入元组；受理号为空则跳过。

    Args:
        record: 接口 ``records`` 中单条对象（含 ``acceptid``、``drgnamecn`` 等）。
        publicity_type: 公示类型展示文案（splxtypeApp 当前选项）。
        is_sync: 是否已同步标记。

    Returns:
        与 ``INSERT`` 列顺序一致的元组；无效时返回 ``None``。
    """
    acceptance_number = (record.get("acceptid") or "").strip()
    if not acceptance_number:
        return None
    return (
        acceptance_number,
        (record.get("drgnamecn") or "").strip(),
        (record.get("drugtype") or "").strip(),
        (record.get("createdate") or "").strip(),
        publicity_type,
        1 if int(is_sync) == 1 else 0,
    )


def insert_cde_review_direct_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    publicity_type: str,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """批量插入直接行政审批公示记录；受理号已存在则跳过。

    依赖 ``acceptance_number`` 上的唯一索引，使用 ``ON CONFLICT(acceptance_number) DO NOTHING``。

    Args:
        db: 数据库客户端。
        records: ``getApprovalList`` 返回的 ``records`` 列表。
        publicity_type: 当前 splxtypeApp 公示类型展示文案。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(inserted, skipped)``。
    """
    inserted, skipped = 0, 0

    def _op() -> None:
        nonlocal inserted, skipped
        inserted, skipped = 0, 0
        for record in records:
            row = _row_from_approval_record(record, publicity_type=publicity_type, is_sync=is_sync)
            if row is None:
                continue
            db.execute(
                "INSERT INTO cde_review_direct ("
                "acceptance_number, drug_name, drug_type, acceptance_date, publicity_type, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(acceptance_number) DO NOTHING",
                row,
            )
            inserted += 1 if db.cursor.rowcount > 0 else 0
            skipped += 1 if db.cursor.rowcount == 0 else 0
        db.commit()

    retry_on_database_lock(_op, "insert_cde_review_direct_batch")
    return inserted, skipped
