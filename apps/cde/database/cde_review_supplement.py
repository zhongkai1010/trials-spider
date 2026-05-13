"""cde_review_supplement 表：补充资料任务公示写入，按受理号唯一去重。"""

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
    """从补充资料查询接口单条 record 组装插入元组；受理号为空则跳过。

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
    acceptance_number = (record.get("acceptid") or "").strip()
    if not acceptance_number:
        return None
    return (
        acceptance_number,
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


def insert_cde_review_supplement_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    publicity_type: str,
    review_department: str,
    review_branch: str,
    type_label: str,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """批量插入补充资料公示记录；受理号已存在则跳过。

    依赖 ``acceptance_number`` 上的唯一索引，使用 ``ON CONFLICT(acceptance_number) DO NOTHING``。

    Args:
        db: 数据库客户端。
        records: ``getNewTaskList`` 返回的 ``records`` 列表。
        publicity_type: 当前公示类型展示文案。
        review_department: 当前审评部门展示文案。
        review_branch: 综合或专业（化药/中药）；生物制品及其它为空字符串。
        type_label: 写入 ``type`` 列的页面维度标签。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(inserted, skipped)``。
    """
    inserted, skipped = 0, 0

    def _op() -> None:
        nonlocal inserted, skipped
        inserted, skipped = 0, 0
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
                continue
            db.execute(
                "INSERT INTO cde_review_supplement ("
                "acceptance_number, drug_name, task_start_time, review_status, "
                "pharmacology_toxicology, clinical, pharmacy, statistics, clinical_pharmacology, "
                "compliance, remark, publicity_type, review_department, review_branch, type, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(acceptance_number) DO NOTHING",
                row,
            )
            inserted += 1 if db.cursor.rowcount > 0 else 0
            skipped += 1 if db.cursor.rowcount == 0 else 0
        db.commit()

    retry_on_database_lock(_op, "insert_cde_review_supplement_batch")
    return inserted, skipped
