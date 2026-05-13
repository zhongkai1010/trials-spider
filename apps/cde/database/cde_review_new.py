"""cde_review_new 表：新报品种公示按 accept_id 唯一 upsert。"""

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


def _lamp_str(value: Any) -> str:
    """将接口进度码转为字符串写入库。"""
    if value is None:
        return ""
    return str(value)


def _row_from_new_task_record(
    record: Dict[str, Any],
    *,
    publicity_type: str,
    review_task_class: str,
    category_from_page: str,
    is_sync: int,
) -> tuple[Any, ...] | None:
    """从 getNewTaskList 单条 record 组装写入元组；受理号为空则跳过。

    Args:
        record: 接口 ``data`` 数组中单条对象。
        publicity_type: 公示类型展示文案。
        review_task_class: 审评任务分类（可含 ANDA 细分或生物制品药品类型后缀）。
        category_from_page: 页面维度类别；化药 ANDA 时为 ``#andatagNewReport`` 当前选项文案。
        is_sync: 是否已同步标记。

    Returns:
        与 ``INSERT`` 列顺序一致的元组；无效时返回 ``None``。
    """
    accept_id = _first_str(
        record,
        ("acceptid", "acceptId", "ACCEPTID", "acceptance_number", "acceptanceNumber", "受理号", "slh"),
    )
    if not accept_id:
        return None
    drug_name = _first_str(record, ("drgnamecn", "drugName", "drug_name", "ypmc"))
    center_entry_time = _first_str(
        record,
        ("taskstrtdate", "taskStrtDate", "center_entry_time", "承办日期"),
    )
    review_status = _first_str(record, ("spzt", "review_status", "审评状态"))
    page_cat = (category_from_page or "").strip()
    category = page_cat or _first_str(
        record,
        (
            "applytype",
            "applyType",
            "splx",
            "jylb",
            "类别",
            "lb",
            "drugType",
            "drugtype",
            "drug_category",
        ),
    )
    return (
        accept_id,
        drug_name,
        center_entry_time,
        review_status,
        _lamp_str(record.get("yldl")),
        _lamp_str(record.get("lc")),
        _lamp_str(record.get("yx")),
        _lamp_str(record.get("tj")),
        _lamp_str(record.get("lcyl")),
        _lamp_str(record.get("hg")),
        (record.get("planChkMemo") or "").strip(),
        publicity_type,
        review_task_class,
        category,
        1 if int(is_sync) == 1 else 0,
    )


def upsert_cde_review_new_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    publicity_type: str,
    review_task_class: str,
    category_from_page: str = "",
    is_sync: int = 0,
) -> Tuple[int, int]:
    """按 ``accept_id`` 批量插入或更新新报品种公示记录。

    Args:
        db: 数据库客户端。
        records: ``getNewTaskList`` 返回的 ``records`` 列表。
        publicity_type: 当前公示类型展示文案。
        review_task_class: 当前审评任务分类（与页面筛选一致）。
        category_from_page: 写入 ``category`` 的页面侧取值（如化药 ANDA 的 ``andatagNewReport`` 选项文案）。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(written, skipped)``：skipped 为无有效受理号条数。
    """
    written, skipped = 0, 0

    def _op() -> None:
        nonlocal written, skipped
        written, skipped = 0, 0
        for record in records:
            row = _row_from_new_task_record(
                record,
                publicity_type=publicity_type,
                review_task_class=review_task_class,
                category_from_page=category_from_page,
                is_sync=is_sync,
            )
            if row is None:
                skipped += 1
                continue
            db.execute(
                "INSERT INTO cde_review_new ("
                "accept_id, drug_name, center_entry_time, review_status, "
                "pharmacology_toxicology, clinical, pharmacy, statistics, clinical_pharmacology, "
                "compliance, remark, publicity_type, review_task_class, category, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(accept_id) DO UPDATE SET "
                "drug_name = excluded.drug_name, "
                "center_entry_time = excluded.center_entry_time, "
                "review_status = excluded.review_status, "
                "pharmacology_toxicology = excluded.pharmacology_toxicology, "
                "clinical = excluded.clinical, "
                "pharmacy = excluded.pharmacy, "
                "statistics = excluded.statistics, "
                "clinical_pharmacology = excluded.clinical_pharmacology, "
                "compliance = excluded.compliance, "
                "remark = excluded.remark, "
                "publicity_type = excluded.publicity_type, "
                "review_task_class = excluded.review_task_class, "
                "category = excluded.category, "
                "is_sync = excluded.is_sync, "
                "updated_at = CURRENT_TIMESTAMP",
                row,
            )
            written += 1 if db.cursor.rowcount > 0 else 0
        db.commit()

    retry_on_database_lock(_op, "upsert_cde_review_new_batch")
    return written, skipped
