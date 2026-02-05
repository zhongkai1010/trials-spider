"""ctr_trials 表: 按登记号查询、插入、更新. 供 scraper 等 worker 使用."""

from typing import List, Optional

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
