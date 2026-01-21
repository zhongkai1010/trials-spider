"""CDE 数据库操作模块（自 cde_parser 迁移）

封装 common.sqlite，提供 cde_trials 初始化与插入/更新、cde_trials_changelog 变更记录。
"""

import logging
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, TypeVar, Union

from common.sqlite import SQLiteClient, DatabaseConfig

from constants import (
    CDE_DB_MAX_RETRIES,
    CDE_DB_RETRY_DELAY,
    CDE_TRIALS_CHANGELOG_INT_FIELDS,
    CDE_TRIALS_CHANGELOG_TRACK_FIELDS,
    CDE_TRIALS_DATA_FIELDS,
    CDE_TRIALS_INT_FIELDS,
)

T = TypeVar("T")


def _retry_on_database_lock(
    operation: Callable[[], T], operation_name: str = "数据库操作"
) -> T:
    """数据库锁定错误时重试。"""
    last_exception: Exception | None = None
    for attempt in range(CDE_DB_MAX_RETRIES):
        try:
            return operation()
        except Exception as e:
            last_exception = e
            msg = str(e).lower()
            if ("locked" in msg or "database is locked" in msg) and attempt < CDE_DB_MAX_RETRIES - 1:
                time.sleep(CDE_DB_RETRY_DELAY * (2**attempt))
                continue
            raise
    if last_exception is not None:
        raise last_exception
    raise RuntimeError(f"{operation_name}失败：未知错误")


def initialize_database_and_table(
    logger: logging.Logger,
    database_path: Path,
    create_if_not_exists: bool = True,
    use_wal_mode: bool = True,
) -> str:
    """初始化数据库与 cde_trials 表，返回数据库路径字符串。"""
    path_str = str(database_path)
    config = DatabaseConfig(use_wal_mode=use_wal_mode, create_if_not_exists=create_if_not_exists)
    db = SQLiteClient(path_str, config)
    try:
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS cde_trials (
            registration_number TEXT PRIMARY KEY,
            first_public_info_date TEXT,
            related_registration_number TEXT,
            drug_name TEXT,
            former_name TEXT,
            drug_type TEXT,
            acceptance_number TEXT,
            indication TEXT,
            professional_title TEXT,
            popular_title TEXT,
            trial_protocol_number TEXT,
            latest_protocol_version TEXT,
            version_date TEXT,
            combined_medication TEXT,
            applicant_name TEXT,
            contact_name TEXT,
            contact_landline TEXT,
            contact_mobile TEXT,
            contact_email TEXT,
            contact_address TEXT,
            contact_zip_code TEXT,
            trial_purpose TEXT,
            trial_classification TEXT,
            trial_phase TEXT,
            design_type TEXT,
            randomization TEXT,
            blinding TEXT,
            trial_scope TEXT,
            age TEXT,
            gender TEXT,
            healthy_volunteers TEXT,
            inclusion_criteria TEXT,
            exclusion_criteria TEXT,
            test_drug TEXT,
            control_drug TEXT,
            primary_endpoints TEXT,
            secondary_endpoints TEXT,
            data_monitoring_committee TEXT,
            insurance_for_subjects TEXT,
            principal_investigator_info TEXT,
            participating_institutions_info TEXT,
            ethics_committee_info TEXT,
            trial_status TEXT,
            trial_status_desc TEXT,
            target_enrollment_domestic INTEGER,
            target_enrollment_foreign INTEGER,
            current_enrollment_domestic INTEGER,
            current_enrollment_foreign INTEGER,
            total_actual_enrollment_domestic INTEGER,
            total_actual_enrollment_foreign INTEGER,
            target_enrollment TEXT,
            current_enrollment TEXT,
            total_actual_enrollment TEXT,
            first_consent_date_domestic TEXT,
            first_consent_date_foreign TEXT,
            first_enrollment_date_domestic TEXT,
            first_enrollment_date_foreign TEXT,
            completion_date_domestic TEXT,
            completion_date_foreign TEXT,
            clinical_trial_results_summary TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            is_analyzed BOOLEAN NOT NULL DEFAULT 0
        )
        """
        db.execute_and_commit(create_table_sql)
        changelog_sql = """
        CREATE TABLE IF NOT EXISTS cde_trials_changelog (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registration_number TEXT NOT NULL,
            collect_date TEXT NOT NULL,
            related_registration_number_old TEXT,
            related_registration_number_new TEXT,
            former_name_old TEXT,
            former_name_new TEXT,
            popular_title_old TEXT,
            popular_title_new TEXT,
            trial_protocol_dup_reason_old TEXT,
            trial_protocol_dup_reason_new TEXT,
            latest_protocol_version_old TEXT,
            latest_protocol_version_new TEXT,
            version_date_old TEXT,
            version_date_new TEXT,
            contact_name_old TEXT,
            contact_name_new TEXT,
            contact_landline_old TEXT,
            contact_landline_new TEXT,
            contact_mobile_old TEXT,
            contact_mobile_new TEXT,
            contact_email_old TEXT,
            contact_email_new TEXT,
            contact_address_old TEXT,
            contact_address_new TEXT,
            contact_zip_code_old TEXT,
            contact_zip_code_new TEXT,
            funding_source_old TEXT,
            funding_source_new TEXT,
            inclusion_criteria_old TEXT,
            inclusion_criteria_new TEXT,
            exclusion_criteria_old TEXT,
            exclusion_criteria_new TEXT,
            insurance_for_subjects_old TEXT,
            insurance_for_subjects_new TEXT,
            principal_investigator_info_old TEXT,
            principal_investigator_info_new TEXT,
            participating_institutions_info_old TEXT,
            participating_institutions_info_new TEXT,
            trial_status_old TEXT,
            trial_status_new TEXT,
            current_enrollment_domestic_old INTEGER,
            current_enrollment_domestic_new INTEGER,
            current_enrollment_foreign_old INTEGER,
            current_enrollment_foreign_new INTEGER,
            created_at TEXT DEFAULT (datetime('now','localtime'))
        )
        """
        db.execute_and_commit(changelog_sql)
        deletion_log_sql = """
        CREATE TABLE IF NOT EXISTS cde_trials_deletion_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registration_number TEXT NOT NULL,
            collect_time TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now','localtime'))
        )
        """
        db.execute_and_commit(deletion_log_sql)
        logger.info("数据库表结构初始化完成")
    finally:
        db.close()
    return path_str


def _cde_trials_exists(db: SQLiteClient, registration_number: str) -> bool:
    r = db.execute("SELECT 1 FROM cde_trials WHERE registration_number = ? LIMIT 1", (registration_number,))
    return r.fetchone() is not None


def _get_cde_trials_field_params(data: Dict) -> Tuple:
    """按 CDE_TRIALS_DATA_FIELDS 顺序从 data 提取 cde_trials 插入/更新参数。"""
    params = []
    for f in CDE_TRIALS_DATA_FIELDS:
        v = data.get(f)
        params.append(v if f in CDE_TRIALS_INT_FIELDS else (v or ""))
    return tuple(params)


def _fetch_cde_trials_row(db: SQLiteClient, registration_number: str) -> Optional[Dict[str, Any]]:
    """从 cde_trials 根据 registration_number 查询用于比对的跟踪字段，不存在返回 None。"""
    cols = ", ".join(CDE_TRIALS_CHANGELOG_TRACK_FIELDS)
    cur = db.execute(
        f"SELECT {cols} FROM cde_trials WHERE registration_number = ? LIMIT 1",
        (registration_number,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    return {f: row[f] for f in CDE_TRIALS_CHANGELOG_TRACK_FIELDS}


def _insert_cde_trials_changelog_row(
    db: SQLiteClient,
    registration_number: str,
    collect_date: str,
    changes: Dict[str, Tuple[Any, Any]],
) -> None:
    """向 cde_trials_changelog 插入一条变更记录，仅写入有差异的字段的 _old、_new。"""
    if not changes:
        return
    cols = ["registration_number", "collect_date"] + [f"{k}_old" for k in changes] + [f"{k}_new" for k in changes]
    vals: List[Any] = [registration_number, collect_date] + [changes[k][0] for k in changes] + [changes[k][1] for k in changes]
    ph = ", ".join(["?"] * len(cols))
    db.execute_and_commit(
        f"INSERT INTO cde_trials_changelog ({', '.join(cols)}) VALUES ({ph})",
        tuple(vals),
    )


def upsert_cde_trials_with_changelog(
    db: SQLiteClient,
    data: Dict,
    collect_date: Optional[str] = None,
) -> None:
    """
    按 registration_number 插入或更新 cde_trials，并在有旧数据且存在差异时写入 cde_trials_changelog。

    - 若 cde_trials 无该 registration_number：直接 INSERT，不写 changelog。
    - 若有旧数据：与解析结果比对 CDE_TRIALS_CHANGELOG_TRACK_FIELDS，仅对差异字段写入 _old/_new；
      写入 changelog 后再 UPDATE cde_trials。
    """
    rn = (data.get("registration_number") or "").strip()
    if not rn:
        return
    collect_date = collect_date or date.today().isoformat()
    fp = _get_cde_trials_field_params(data)

    def _op() -> None:
        if not _cde_trials_exists(db, rn):
            cols = ", ".join(["registration_number"] + CDE_TRIALS_DATA_FIELDS + ["is_analyzed", "created_at", "updated_at"])
            ph = ", ".join(["?"] * (len(CDE_TRIALS_DATA_FIELDS) + 1)) + ", 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP"
            db.execute_and_commit(f"INSERT INTO cde_trials ({cols}) VALUES ({ph})", (rn,) + fp)
            return
        old = _fetch_cde_trials_row(db, rn)
        if old is None:
            cols = ", ".join(["registration_number"] + CDE_TRIALS_DATA_FIELDS + ["is_analyzed", "created_at", "updated_at"])
            ph = ", ".join(["?"] * (len(CDE_TRIALS_DATA_FIELDS) + 1)) + ", 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP"
            db.execute_and_commit(f"INSERT INTO cde_trials ({cols}) VALUES ({ph})", (rn,) + fp)
            return
        changes: Dict[str, Tuple[Any, Any]] = {}
        for f in CDE_TRIALS_CHANGELOG_TRACK_FIELDS:
            old_v = old.get(f)
            new_v = data.get(f)
            if f in CDE_TRIALS_CHANGELOG_INT_FIELDS:
                if (old_v if old_v is not None else 0) != (new_v if new_v is not None else 0):
                    changes[f] = (old_v, new_v)
            else:
                if (str(old_v or "")) != (str(new_v or "")):
                    changes[f] = (old_v, new_v)
        if changes:
            _insert_cde_trials_changelog_row(db, rn, collect_date, changes)
        set_clause = ", ".join([f"{f} = ?" for f in CDE_TRIALS_DATA_FIELDS])
        db.execute_and_commit(
            f"UPDATE cde_trials SET {set_clause}, updated_at = CURRENT_TIMESTAMP, is_analyzed = 0 WHERE registration_number = ?",
            fp + (rn,),
        )

    _retry_on_database_lock(_op, "插入或更新 cde_trials")


def log_missing_files_to_cde_trials_deletion_log(
    database_path: Union[str, Path],
    save_dir: Path,
    collect_time: Optional[str] = None,
    logger: Optional[logging.Logger] = None,
) -> int:
    """
    从 cde_trials 取全部 registration_number，与 save_dir 下 *.html 的 stem 比对；
    在库中但目录下无对应文件的，写入 cde_trials_deletion_log。
    collect_time 默认当前时间，格式 YYYY-MM-DD HH:MM:SS。返回写入条数。
    """
    path_str = str(database_path).strip() if database_path else ""
    if not path_str:
        if logger:
            logger.debug("database_path 为空，跳过缺失文件删除记录")
        return 0
    collect_time = collect_time or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    file_stems: set = set()
    if save_dir.exists() and save_dir.is_dir():
        for f in save_dir.glob("*.html"):
            if f.is_file():
                file_stems.add(f.stem)
    config = DatabaseConfig(use_wal_mode=True, create_if_not_exists=True)
    db = SQLiteClient(path_str, config)
    try:
        cur = db.execute("SELECT registration_number FROM cde_trials")
        rows = cur.fetchall()
        db_regs = [row["registration_number"] for row in rows if row["registration_number"]]
        missing = [rn for rn in db_regs if (rn or "").strip() and (rn or "").strip() not in file_stems]
        n = 0
        for rn in missing:
            rn = (rn or "").strip()
            if not rn:
                continue
            db.execute_and_commit(
                "INSERT INTO cde_trials_deletion_log (registration_number, collect_time) VALUES (?, ?)",
                (rn, collect_time),
            )
            n += 1
        return n
    except Exception as e:
        if logger:
            logger.warning("缺失文件比对或写入 cde_trials_deletion_log 失败: %s", e)
        return 0
    finally:
        db.close()
