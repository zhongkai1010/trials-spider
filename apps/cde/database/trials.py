"""cde_trials 表：插入、更新、统计与分页查询。"""

from typing import Dict, Tuple

from common.sqlite import SQLiteClient

from constants import CDE_TRIALS_DATA_FIELDS, CDE_TRIALS_INT_FIELDS

from .db import retry_on_database_lock


def count_cde_trials_all(db: SQLiteClient) -> int:
    """统计 cde_trials 中所有记录数。"""
    db.execute("SELECT COUNT(*) AS n FROM cde_trials")
    row = db.fetchone()
    return int(row["n"] or 0) if row else 0


def fetch_cde_trials_all_range(
    db: SQLiteClient,
    offset: int,
    limit: int,
) -> list:
    """
    分页查询 cde_trials 中所有记录，返回 registration_number、applicant_name、
    contact_name、contact_landline、contact_mobile、contact_email、contact_address、contact_zip_code、
    principal_investigator_info、participating_institutions_info。
    """
    db.execute(
        """SELECT registration_number, applicant_name, contact_name, contact_landline,
                  contact_mobile, contact_email, contact_address, contact_zip_code,
                  principal_investigator_info, participating_institutions_info
           FROM cde_trials ORDER BY registration_number
           LIMIT ? OFFSET ?""",
        (limit, offset),
    )
    rows = db.fetchall()
    return [dict(r) for r in rows] if rows else []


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


def upsert_cde_trials(db: SQLiteClient, data: Dict) -> None:
    """
    按 registration_number 插入或更新 cde_trials。

    - 若无该 registration_number：INSERT。
    - 若已存在：UPDATE。
    """
    rn = (data.get("registration_number") or "").strip()
    if not rn:
        return
    fp = _get_cde_trials_field_params(data)

    def _op() -> None:
        if not _cde_trials_exists(db, rn):
            cols = ", ".join(["registration_number"] + CDE_TRIALS_DATA_FIELDS + ["created_at", "updated_at"])
            # 占位符：registration_number(1) + CDE_TRIALS_DATA_FIELDS(N) + created_at/updated_at 用 CURRENT_TIMESTAMP
            ph = ", ".join(["?"] * (1 + len(CDE_TRIALS_DATA_FIELDS))) + ", CURRENT_TIMESTAMP, CURRENT_TIMESTAMP"
            db.execute_and_commit(f"INSERT INTO cde_trials ({cols}) VALUES ({ph})", (rn,) + fp)
        else:
            set_clause = ", ".join([f"{f} = ?" for f in CDE_TRIALS_DATA_FIELDS])
            db.execute_and_commit(
                f"UPDATE cde_trials SET {set_clause}, updated_at = CURRENT_TIMESTAMP WHERE registration_number = ?",
                fp + (rn,),
            )

    retry_on_database_lock(_op, "插入或更新 cde_trials")
