"""cde_problem 表：共性问题公示按 id_code 唯一 upsert。"""

from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock


def _row_from_problem_record(
    record: Dict[str, Any],
    *,
    problem_type: str,
    is_sync: int,
) -> tuple[Any, ...] | None:
    """从 getCommonQuestionList 单条 record 组装写入元组。

    接口字段：``idCODE``、``answerContent``、``publishTime``；问题正文键名为 ``probleContent`` 或 ``problemContent``。

    Args:
        record: ``data.records`` 中单条对象。
        problem_type: 当前 tab 对应固定类型（与业务约定一致）。
        is_sync: 是否同步标记。

    Returns:
        与 ``INSERT`` 列顺序一致的元组；``idCODE`` 为空时返回 ``None``。
    """
    id_code = str(record.get("idCODE") or "").strip()
    if not id_code:
        return None

    answer_content = str(record.get("answerContent") or "").strip()
    problem_content = str(record.get("probleContent") or record.get("problemContent") or "").strip()
    publish_time = str(record.get("publishTime") or "").strip()

    return (
        id_code,
        problem_type,
        answer_content,
        problem_content,
        publish_time,
        1 if int(is_sync) == 1 else 0,
    )


def upsert_cde_problem_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    problem_type: str,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """按 ``id_code`` 批量插入或更新共性问题列表记录。

    Args:
        db: 数据库客户端。
        records: ``getCommonQuestionList`` 返回的 ``records`` 列表。
        problem_type: 当前 tab 固定类型。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(written, skipped)``。
    """
    written, skipped = 0, 0

    def _op() -> None:
        nonlocal written, skipped
        written, skipped = 0, 0
        for record in records:
            row = _row_from_problem_record(record, problem_type=problem_type, is_sync=is_sync)
            if row is None:
                skipped += 1
                continue
            db.execute(
                "INSERT INTO cde_problem ("
                "id_code, problem_type, answer_content, problem_content, publish_time, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id_code) DO UPDATE SET "
                "problem_type = excluded.problem_type, "
                "answer_content = excluded.answer_content, "
                "problem_content = excluded.problem_content, "
                "publish_time = excluded.publish_time, "
                "is_sync = excluded.is_sync, "
                "updated_at = CURRENT_TIMESTAMP",
                row,
            )
            written += 1 if db.cursor.rowcount > 0 else 0
        db.commit()

    retry_on_database_lock(_op, "upsert_cde_problem_batch")
    return written, skipped
