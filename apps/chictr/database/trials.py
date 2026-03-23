"""ctr_trials 表: 按登记号查询、插入、更新. 供 scraper 等 worker 使用."""

from typing import Dict, List, Optional

from common.database import SQLiteClient, retry_on_database_lock


def exists_by_registration_number(db: SQLiteClient, registration_number: str) -> bool:
    """根据登记号判断 ctr_trials 中是否存在记录."""
    rn = (registration_number or "").strip()
    if not rn:
        return False
    db.execute("SELECT 1 FROM ctr_trials WHERE registration_number = ? LIMIT 1", (rn,))
    row = db.fetchone()
    return row is not None


def insert_trial(
    db: SQLiteClient,
    registration_number: str,
    research_title: Optional[str] = None,
    institution: Optional[str] = None,
    trial_id: Optional[str] = None,
    research_type: Optional[str] = None,
    registration_time: Optional[str] = None,
    history_url: Optional[str] = None,
) -> None:
    """向 ctr_trials 插入一条记录. 仅写入传入字段, 其余用表默认值."""

    def _op() -> None:
        db.execute(
            """
            INSERT INTO ctr_trials (
                registration_number, research_title, institution, trial_id,
                research_type, registration_time, history_url
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                (registration_number or "").strip(),
                research_title or None,
                institution or None,
                trial_id or None,
                research_type or None,
                registration_time or None,
                history_url or None,
            ),
        )
        db.commit()

    retry_on_database_lock(_op, "插入 ctr_trials")


def update_trial_by_registration_number(
    db: SQLiteClient,
    registration_number: str,
    research_title: Optional[str] = None,
    institution: Optional[str] = None,
    trial_id: Optional[str] = None,
    research_type: Optional[str] = None,
    registration_time: Optional[str] = None,
    history_url: Optional[str] = None,
) -> None:
    """按登记号更新 ctr_trials 的可更新字段. 仅更新传入的非 None 字段及 updated_at; 未传入的列保持不变."""

    rn = (registration_number or "").strip()
    if not rn:
        return

    set_parts: List[str] = ["updated_at = CURRENT_TIMESTAMP"]
    params: List[Optional[str]] = []
    if research_title is not None:
        set_parts.append("research_title = ?")
        params.append(research_title)
    if institution is not None:
        set_parts.append("institution = ?")
        params.append(institution)
    if trial_id is not None:
        set_parts.append("trial_id = ?")
        params.append(trial_id)
    if research_type is not None:
        set_parts.append("research_type = ?")
        params.append(research_type)
    if registration_time is not None:
        set_parts.append("registration_time = ?")
        params.append(registration_time)
    if history_url is not None:
        set_parts.append("history_url = ?")
        params.append(history_url)
    params.append(rn)
    sql = "UPDATE ctr_trials SET " + ", ".join(set_parts) + " WHERE registration_number = ?"

    def _op() -> None:
        db.execute(sql, tuple(params))
        db.commit()

    retry_on_database_lock(_op, "更新 ctr_trials")


def get_undownloaded_trials(
    db: SQLiteClient,
    limit: int,
    offset: int = 0,
) -> List[Dict[str, object]]:
    """按范围获取 is_download=0 的试验（trial_id 非空），用于详情页下载。

    Returns:
        每行为 dict，至少含 trial_id、registration_number 等字段。
    """
    rows = db.query(
        """
        SELECT id, registration_number, trial_id, registration_time
        FROM ctr_trials
        WHERE is_download = 0 AND trial_id IS NOT NULL AND trial_id != ''
        ORDER BY id
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    )
    return rows


def batch_update_is_download_by_trial_id(
    db: SQLiteClient,
    trial_ids: List[str],
    is_download: int = 1,
) -> int:
    """按 trial_id 批量更新 ctr_trials 的 is_download。返回更新行数。"""
    if not trial_ids:
        return 0

    result: List[int] = []

    def _op() -> None:
        placeholders = ",".join("?" * len(trial_ids))
        sql = (
            "UPDATE ctr_trials SET is_download = ?, updated_at = CURRENT_TIMESTAMP "
            "WHERE trial_id IN (" + placeholders + ")"
        )
        db.execute(sql, [is_download] + list(trial_ids))
        db.commit()
        result.append(db.cursor.rowcount)

    retry_on_database_lock(_op, "批量更新 ctr_trials is_download")
    return result[0] if result else 0


def count_is_update_zero(db: SQLiteClient) -> int:
    """查询 ctr_trials 中 is_update=0 的记录总数。"""
    cur = db.execute("SELECT COUNT(*) FROM ctr_trials WHERE is_update = 0", ())
    row = cur.fetchone()
    return int(row[0]) if row else 0


def get_unupdated_trials(
    db: SQLiteClient,
    limit: int,
    offset: int = 0,
) -> List[Dict[str, object]]:
    """按范围获取 is_update=0 的试验（history_url 非空），用于历史版本列表解析。

    Returns:
        每行为 dict，含 id、registration_number、history_url 等。
    """
    return db.query(
        """
        SELECT id, registration_number, history_url
        FROM ctr_trials
        WHERE is_update = 0 AND history_url IS NOT NULL AND history_url != ''
        ORDER BY id
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    )


def set_is_update_by_id(db: SQLiteClient, row_id: int, is_update: int = 1) -> int:
    """按 id 将单条 ctr_trials 的 is_update 置为指定值。返回更新行数（0 或 1）。"""
    cur = db.execute(
        "UPDATE ctr_trials SET is_update = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (is_update, row_id),
    )
    db.commit()
    return cur.rowcount


def batch_set_is_update_by_ids(db: SQLiteClient, ids: List[int], is_update: int = 1) -> int:
    """按 id 批量将 ctr_trials 的 is_update 置为指定值。返回更新行数。"""
    if not ids:
        return 0
    placeholders = ",".join("?" * len(ids))
    sql = "UPDATE ctr_trials SET is_update = ?, updated_at = CURRENT_TIMESTAMP WHERE id IN (" + placeholders + ")"
    cur = db.execute(sql, [is_update] + list(ids))
    db.commit()
    return cur.rowcount


def count_delete_status_zero(db: SQLiteClient) -> int:
    """查询 ctr_trials 中 delete_status=0 的记录总数。"""
    cur = db.execute("SELECT COUNT(*) FROM ctr_trials WHERE delete_status = 0", ())
    row = cur.fetchone()
    return int(row[0]) if row else 0


def get_unchecked_delete_status_trials(
    db: SQLiteClient,
    limit: int,
    offset: int = 0,
) -> List[Dict[str, object]]:
    """按范围获取 delete_status=0 且 trial_id 非空的试验，用于状态检查。

    Returns:
        每行为 dict，含 id、trial_id、registration_number。
    """
    return db.query(
        """
        SELECT id, trial_id, registration_number
        FROM ctr_trials
        WHERE delete_status = 0 AND trial_id IS NOT NULL AND trial_id != '' AND registration_number != ''
        ORDER BY id
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    )


def set_delete_status_by_id(db: SQLiteClient, row_id: int, delete_status: int) -> int:
    """按 id 将单条 ctr_trials 的 delete_status 置为指定值（1=存在，2=不存在）。返回更新行数（0 或 1）。"""
    cur = db.execute(
        "UPDATE ctr_trials SET delete_status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (delete_status, row_id),
    )
    db.commit()
    return cur.rowcount


def count_is_update_one_and_delete_status_not_two(db: SQLiteClient) -> int:
    """查询 ctr_trials 中 is_update=1 且 delete_status!=2 的记录总数。"""
    cur = db.execute("SELECT COUNT(*) FROM ctr_trials WHERE is_update = 1 AND delete_status != 2", ())
    row = cur.fetchone()
    return int(row[0]) if row else 0


def reset_all_is_update_to_zero(db: SQLiteClient) -> int:
    """将 ctr_trials 表中所有记录的 is_update 设置为 0。返回更新行数。"""
    cur = db.execute(
        "UPDATE ctr_trials SET is_update = 0, updated_at = CURRENT_TIMESTAMP",
        (),
    )
    db.commit()
    return cur.rowcount
