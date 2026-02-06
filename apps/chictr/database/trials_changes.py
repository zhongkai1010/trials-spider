"""ctr_trials_changes 表 CRUD，供 change_scraper、change_download 等 worker 使用。"""

from typing import List

from common.database import SQLiteClient


def ctr_trials_change_exists(
    db: SQLiteClient, registration_number: str, version_time: str
) -> bool:
    """检查 (registration_number, version_time) 是否已存在。"""
    if not (registration_number or "").strip():
        return True
    cur = db.execute(
        "SELECT 1 FROM ctr_trials_changes WHERE registration_number = ? AND version_time = ? LIMIT 1",
        (registration_number.strip(), (version_time or "").strip()),
    )
    return cur.fetchone() is not None


def insert_ctr_trial_change(
    db: SQLiteClient,
    registration_number: str,
    version_time: str,
    file_url: str = "",
    is_download: int = 0,
) -> bool:
    """插入一条 ctr_trials_changes。同 (registration_number, version_time) 已存在则跳过返回 False，否则插入返回 True。
    version_time 建议仅存年月日，如 2016-10-26。
    """
    reg = (registration_number or "").strip()
    vt = (version_time or "").strip()
    if not reg:
        return False
    if ctr_trials_change_exists(db, reg, vt):
        return False
    db.execute(
        """
        INSERT INTO ctr_trials_changes (registration_number, version_time, file_url, is_download)
        VALUES (?, ?, ?, ?)
        """,
        (reg, vt, (file_url or "").strip(), is_download),
    )
    db.commit()
    return True


def get_undownloaded_changes(
    db: SQLiteClient,
    limit: int,
    offset: int = 0,
) -> List[dict]:
    """按范围获取 is_download=0 的历史版本记录，用于 change_download 下载。

    Returns:
        每行为 dict，含 id、registration_number、version_time、file_url。
    """
    return db.query(
        """
        SELECT id, registration_number, version_time, file_url
        FROM ctr_trials_changes
        WHERE is_download = 0
        ORDER BY id
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    )


def set_is_download_by_id(db: SQLiteClient, row_id: int, is_download: int = 1) -> int:
    """按 id 将单条 ctr_trials_changes 的 is_download 置为指定值。返回更新行数（0 或 1）。"""
    cur = db.execute(
        "UPDATE ctr_trials_changes SET is_download = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (is_download, row_id),
    )
    db.commit()
    return cur.rowcount
