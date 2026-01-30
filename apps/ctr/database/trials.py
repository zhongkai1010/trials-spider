"""ctr_trials 表 CRUD 及批量写入。"""

import sqlite3
import time
from datetime import datetime
from typing import List, Optional, Tuple

from common.database import SQLiteClient
from utils.constants import DEFAULT_EMPTY_STRING, FIELD_REGISTRATION_NUMBER

BATCH_OPERATION_MAX_RETRIES = 3
BATCH_OPERATION_RETRY_DELAY_SEC = 0.1


def _get_current_timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def ctr_trials_exists(db: SQLiteClient, registration_number: str) -> bool:
    """检查 ctr_trials 表中数据是否存在。"""
    r = db.execute("SELECT 1 FROM ctr_trials WHERE registration_number = ? LIMIT 1", (registration_number,))
    return r.fetchone() is not None


def insert_ctr_trials_if_not_exists(db: SQLiteClient, data: dict) -> bool:
    """向 ctr_trials 表插入数据（仅在不存在时插入）。"""
    registration_number = data.get("registration_number") or ""
    research_title = data.get("research_title") or ""
    institution = data.get("institution") or ""
    proj_id = data.get("id") or ""
    research_type = data.get("research_type") or ""
    registration_time = data.get("registration_time") or ""

    if ctr_trials_exists(db, registration_number):
        return False

    ts = _get_current_timestamp()
    db.execute_and_commit(
        """
        INSERT INTO ctr_trials (
            registration_number, research_title, institution, id,
            research_type, registration_time, is_download, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
        """,
        (registration_number, research_title, institution, proj_id, research_type, registration_time, ts, ts),
    )
    return True


def update_ctr_trials_is_download(db: SQLiteClient, registration_number: str, is_download: int = 1) -> None:
    """更新 ctr_trials 的 is_download 字段。"""
    db.execute_and_commit("UPDATE ctr_trials SET is_download = ? WHERE registration_number = ?", (is_download, registration_number))


def get_ctr_trials_undownloaded_count(db: SQLiteClient) -> int:
    """获取 ctr_trials 表中未下载的试验数据总数（is_download = 0 且 id 非空）。"""
    row = db.execute(
        "SELECT COUNT(*) FROM ctr_trials WHERE is_download = 0 AND id IS NOT NULL AND id != ''"
    ).fetchone()
    return row[0] if row else 0


def get_ctr_trials_undownloaded_data(
    db: SQLiteClient, limit: Optional[int] = None, offset: int = 0
) -> List[Tuple[str, str]]:
    """获取 ctr_trials 表中未下载的试验数据（is_download = 0），支持分页。

    Returns:
        List[Tuple[registration_number, id]]:
    """
    if limit is not None:
        rows = db.execute(
            """
            SELECT registration_number, id
            FROM ctr_trials
            WHERE is_download = 0 AND id IS NOT NULL AND id != ''
            ORDER BY registration_number
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
    else:
        rows = db.execute(
            """
            SELECT registration_number, id
            FROM ctr_trials
            WHERE is_download = 0 AND id IS NOT NULL AND id != ''
            ORDER BY registration_number
            """
        ).fetchall()
    return [(r[0], r[1]) for r in rows]


def batch_update_ctr_trials_is_download(
    db: SQLiteClient,
    registration_numbers: List[str],
    is_download: int = 1,
) -> int:
    """批量更新 ctr_trials 的 is_download 字段。返回更新行数。"""
    if not registration_numbers:
        return 0
    ts = _get_current_timestamp()
    try:
        db.conn.execute("BEGIN TRANSACTION")
        n = 0
        for rn in registration_numbers:
            c = db.conn.execute(
                "UPDATE ctr_trials SET is_download = ?, updated_at = ? WHERE registration_number = ?",
                (is_download, ts, rn),
            )
            n += c.rowcount
        db.conn.execute("COMMIT")
        return n
    except (sqlite3.OperationalError, sqlite3.DatabaseError):
        db.conn.execute("ROLLBACK")
        raise


def batch_insert_or_update_ctr_trials(db: SQLiteClient, data_list: List[dict]) -> tuple[int, int]:
    """批量插入或更新 ctr_trials。"""
    if not data_list:
        return 0, 0

    for attempt in range(BATCH_OPERATION_MAX_RETRIES):
        try:
            insert_count = 0
            update_count = 0
            ts = _get_current_timestamp()
            db.conn.execute("BEGIN TRANSACTION")
            try:
                for data in data_list:
                    registration_number = data.get("registration_number") or ""
                    research_title = data.get("research_title") or ""
                    institution = data.get("institution") or ""
                    proj_id = data.get("id") or ""
                    research_type = data.get("research_type") or ""
                    registration_time = data.get("registration_time") or ""

                    if ctr_trials_exists(db, registration_number):
                        db.conn.execute(
                            "UPDATE ctr_trials SET is_download = 0, updated_at = ? WHERE registration_number = ?",
                            (ts, registration_number),
                        )
                        update_count += 1
                    else:
                        db.conn.execute(
                            """
                            INSERT INTO ctr_trials (
                                registration_number, research_title, institution, id,
                                research_type, registration_time, is_download, created_at, updated_at
                            ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?)
                            """,
                            (registration_number, research_title, institution, proj_id, research_type, registration_time, ts, ts),
                        )
                        insert_count += 1
                db.conn.execute("COMMIT")
                return insert_count, update_count
            except sqlite3.Error:
                db.conn.execute("ROLLBACK")
                raise
        except sqlite3.OperationalError as e:
            err = str(e).lower()
            if ("locked" in err or "database is locked" in err) and attempt < BATCH_OPERATION_MAX_RETRIES - 1:
                time.sleep(BATCH_OPERATION_RETRY_DELAY_SEC * (2**attempt))
                continue
            raise
        except sqlite3.Error:
            raise

    return 0, 0


def save_page_data(
    row_data_list: List[dict],
    thread_db: SQLiteClient,
    thread_id: int,
    use_batch: bool = True,
) -> tuple[int, int]:
    """保存页面数据到 ctr_trials（支持批量）。"""
    import logging

    log = logging.getLogger(__name__)
    if not row_data_list:
        return 0, 0

    if use_batch:
        try:
            insert_count, update_count = batch_insert_or_update_ctr_trials(thread_db, row_data_list)
            success = insert_count + update_count
            if insert_count > 0:
                log.info("  线程 %d 批量插入 %d 条数据成功", thread_id, insert_count)
            if update_count > 0:
                log.info("  线程 %d 批量更新 %d 条数据成功", thread_id, update_count)
            return success, 0
        except (sqlite3.OperationalError, sqlite3.DatabaseError) as e:
            log.warning("  线程 %d 批量操作失败，回退到逐条处理: %s", thread_id, e)
            return save_page_data_fallback(row_data_list, thread_db, thread_id)

    return save_page_data_fallback(row_data_list, thread_db, thread_id)


def save_page_data_fallback(
    row_data_list: List[dict],
    thread_db: SQLiteClient,
    thread_id: int,
) -> tuple[int, int]:
    """逐条保存到 ctr_trials（降级）。"""
    import logging

    log = logging.getLogger(__name__)
    success_count = 0
    error_count = 0

    for row_data in row_data_list:
        rn = row_data.get(FIELD_REGISTRATION_NUMBER, DEFAULT_EMPTY_STRING)
        try:
            if insert_ctr_trials_if_not_exists(thread_db, row_data):
                success_count += 1
                log.info("  线程 %d 新增数据成功：注册号=%s", thread_id, rn)
            else:
                update_ctr_trials_is_download(thread_db, rn, is_download=0)
                success_count += 1
                log.info("  线程 %d 数据已存在，跳过：注册号=%s", thread_id, rn)
        except (sqlite3.OperationalError, sqlite3.DatabaseError, sqlite3.IntegrityError) as e:
            error_count += 1
            log.error("  线程 %d 新增数据失败：注册号=%s, 错误=%s", thread_id, rn, e)

    return success_count, error_count
