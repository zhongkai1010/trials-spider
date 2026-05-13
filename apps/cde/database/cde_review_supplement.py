"""cde_review_supplement 表：补充资料任务公示按 accept_id 唯一 upsert。"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _lamp_str(value: Any) -> str:
    """将接口进度码转为字符串写入库。"""
    if value is None:
        return ""
    return str(value)


def _row_from_supplement_record(
    record: Dict[str, Any],
    *,
    publicity_type: str,
    review_department: str,
    review_branch: str,
    type_label: str,
    is_sync: int,
) -> tuple[Any, ...] | None:
    """从补充资料查询接口单条 record 组装写入元组；受理号为空则跳过。

    Args:
        record: ``getNewTaskList``（fb）单条对象。
        publicity_type: 公示类型展示文案。
        review_department: 审评部门展示文案。
        review_branch: 综合或专业（化药/中药补充资料）；其它场景为空字符串。
        type_label: 与页面查询维度一致，写入 ``type`` 列。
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
        (record.get("taskstrtdate") or "").strip(),
        (record.get("spzt") or "").strip(),
        _lamp_str(record.get("yldl")),
        _lamp_str(record.get("lc")),
        _lamp_str(record.get("yx")),
        _lamp_str(record.get("tj")),
        _lamp_str(record.get("lcyl")),
        _lamp_str(record.get("hg")),
        (record.get("planChkMemo") or "").strip(),
        publicity_type,
        review_department,
        review_branch,
        type_label,
        1 if int(is_sync) == 1 else 0,
    )


def upsert_cde_review_supplement_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    publicity_type: str,
    review_department: str,
    review_branch: str,
    type_label: str,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """按 ``accept_id`` 批量插入或更新补充资料公示记录。

    Args:
        db: 数据库客户端。
        records: ``getNewTaskList`` 返回的 ``records`` 列表。
        publicity_type: 当前公示类型展示文案。
        review_department: 当前审评部门展示文案。
        review_branch: 综合或专业（化药/中药）；生物制品及其它为空字符串。
        type_label: 写入 ``type`` 列的页面维度标签。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(written, skipped)``。
    """
    written, skipped = 0, 0

    def _op() -> None:
        nonlocal written, skipped
        written, skipped = 0, 0
        for record in records:
            row = _row_from_supplement_record(
                record,
                publicity_type=publicity_type,
                review_department=review_department,
                review_branch=review_branch,
                type_label=type_label,
                is_sync=is_sync,
            )
            if row is None:
                skipped += 1
                continue
            db.execute(
                "INSERT INTO cde_review_supplement ("
                "accept_id, drug_name, task_start_time, review_status, "
                "pharmacology_toxicology, clinical, pharmacy, statistics, clinical_pharmacology, "
                "compliance, remark, publicity_type, review_department, review_branch, type, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(accept_id) DO UPDATE SET "
                "drug_name = excluded.drug_name, "
                "task_start_time = excluded.task_start_time, "
                "review_status = excluded.review_status, "
                "pharmacology_toxicology = excluded.pharmacology_toxicology, "
                "clinical = excluded.clinical, "
                "pharmacy = excluded.pharmacy, "
                "statistics = excluded.statistics, "
                "clinical_pharmacology = excluded.clinical_pharmacology, "
                "compliance = excluded.compliance, "
                "remark = excluded.remark, "
                "publicity_type = excluded.publicity_type, "
                "review_department = excluded.review_department, "
                "review_branch = excluded.review_branch, "
                "type = excluded.type, "
                "is_sync = excluded.is_sync, "
                "updated_at = CURRENT_TIMESTAMP",
                row,
            )
            written += 1 if db.cursor.rowcount > 0 else 0
        db.commit()

    retry_on_database_lock(_op, "upsert_cde_review_supplement_batch")
    return written, skipped
