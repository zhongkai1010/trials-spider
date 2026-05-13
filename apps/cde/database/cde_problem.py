"""cde_problem 表：共性问题公示列表写入，(problem_type, id_code) 已存在则跳过。"""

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


def _row_from_problem_record(
    record: Dict[str, Any],
    *,
    problem_type: str,
    is_sync: int,
) -> tuple[Any, ...] | None:
    """从 getCommonQuestionList 单条 record 组装插入元组。

    Args:
        record: ``data.records`` 中单条对象。
        problem_type: 当前 tab 名称（与页面一致）。
        is_sync: 是否同步标记。

    Returns:
        与 ``INSERT`` 列顺序一致的元组；``id_code`` 为空时返回 ``None``。
    """
    id_code = _first_str(
        record,
        (
            "id",
            "cqId",
            "cqID",
            "CQID",
            "questionId",
            "questionID",
            "commonQuestionId",
            "commonquestionid",
            "id_code",
            "idCode",
            "IDCODE",
            "uuid",
            "UUID",
        ),
    )
    if not id_code:
        return None

    answer_content = _first_str(
        record,
        (
            "answer",
            "answerContent",
            "answer_content",
            "reply",
            "replyContent",
            "hdnr",
            "hfnr",
        ),
    )
    problem_content = _first_str(
        record,
        (
            "question",
            "questionTitle",
            "title",
            "problemTitle",
            "problem_content",
            "problemContent",
            "wtms",
            "content",
            "name",
        ),
    )
    publish_time = _first_str(
        record,
        (
            "publishDate",
            "publishTime",
            "publish_time",
            "publicTime",
            "createTime",
            "createDate",
            "noticedate",
            "noticeDate",
            "gssj",
        ),
    )

    return (
        id_code,
        problem_type,
        answer_content,
        problem_content,
        publish_time,
        1 if int(is_sync) == 1 else 0,
    )


def insert_cde_problem_batch(
    db: SQLiteClient,
    records: List[Dict[str, Any]],
    *,
    problem_type: str,
    is_sync: int = 0,
) -> Tuple[int, int]:
    """批量插入共性问题列表记录；(problem_type, id_code) 已存在则跳过。

    Args:
        db: 数据库客户端。
        records: ``getCommonQuestionList`` 返回的 ``records`` 列表。
        problem_type: 当前 tab 名称。
        is_sync: 写入 ``is_sync`` 列，默认 0。

    Returns:
        ``(inserted, skipped)``。
    """
    inserted, skipped = 0, 0

    def _op() -> None:
        nonlocal inserted, skipped
        inserted, skipped = 0, 0
        for record in records:
            row = _row_from_problem_record(record, problem_type=problem_type, is_sync=is_sync)
            if row is None:
                continue
            db.execute(
                "INSERT INTO cde_problem ("
                "id_code, problem_type, answer_content, problem_content, publish_time, is_sync"
                ") VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(problem_type, id_code) DO NOTHING",
                row,
            )
            inserted += 1 if db.cursor.rowcount > 0 else 0
            skipped += 1 if db.cursor.rowcount == 0 else 0
        db.commit()

    retry_on_database_lock(_op, "insert_cde_problem_batch")
    return inserted, skipped
