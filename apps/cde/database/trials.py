"""cde_trials 表：插入、更新、统计与分页查询。"""

from typing import Dict, List, Tuple

from common.database import SQLiteClient, retry_on_database_lock

from constants import CDE_TRIALS_DATA_FIELDS, CDE_TRIALS_INT_FIELDS


def count_parsed_cde_trials(db: SQLiteClient) -> int:
    """统计 cde_trials 中已解析的记录数（is_parsed = 1）。"""
    db.execute("SELECT COUNT(*) AS n FROM cde_trials WHERE is_parsed = 1")
    row = db.fetchone()
    return int(row["n"] or 0) if row else 0


def fetch_all_registration_numbers(db: SQLiteClient) -> list[str]:
    """获取 cde_trials 表中所有注册号。

    Returns:
        注册号列表（已去重和过滤空值）
    """
    db.execute("SELECT registration_number FROM cde_trials")
    rows = db.fetchall()
    registration_numbers = {
        str(row["registration_number"]).strip()
        for row in rows
        if row["registration_number"] and str(row["registration_number"]).strip()
    }
    return list(registration_numbers)


def fetch_parsed_cde_trials_range(
    db: SQLiteClient,
    offset: int,
    limit: int,
) -> list:
    """
    分页查询 cde_trials 中已解析的记录（is_parsed = 1），返回 registration_number、applicant_name、
    contact_name、contact_landline、contact_mobile、contact_email、contact_address、contact_zip_code、
    principal_investigator_info、participating_institutions_info。
    """
    db.execute(
        """SELECT registration_number, applicant_name, contact_name, contact_landline,
                  contact_mobile, contact_email, contact_address, contact_zip_code,
                  principal_investigator_info, participating_institutions_info
           FROM cde_trials WHERE is_parsed = 1 ORDER BY registration_number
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
        """使用 INSERT OR REPLACE 简化插入/更新逻辑。

        - registration_number 作为主键/唯一键时，OR REPLACE 会在冲突时用新行替换旧行
        - is_parsed 始终写入 1
        - created_at / updated_at 由数据库使用 CURRENT_TIMESTAMP 填充
        """
        cols = ", ".join(["registration_number"] + CDE_TRIALS_DATA_FIELDS + ["is_parsed", "created_at", "updated_at"])
        # 占位符：registration_number(1) + CDE_TRIALS_DATA_FIELDS(N) + is_parsed(1) + created_at/updated_at 用 CURRENT_TIMESTAMP
        ph = ", ".join(["?"] * (1 + len(CDE_TRIALS_DATA_FIELDS) + 1)) + ", CURRENT_TIMESTAMP, CURRENT_TIMESTAMP"
        params = (rn,) + fp + (1,)
        db.execute_and_commit(f"INSERT OR REPLACE INTO cde_trials ({cols}) VALUES ({ph})", params)

    retry_on_database_lock(_op, "插入或更新 cde_trials")


def upsert_cde_trials_batch(db: SQLiteClient, data_list: List[Dict]) -> None:
    """
    批量插入或更新 cde_trials。

    Args:
        db: 数据库客户端
        data_list: 数据字典列表，每个字典包含 registration_number 和其他字段
    """
    if not data_list:
        return

    # 过滤掉没有 registration_number 的记录
    valid_data = []
    for data in data_list:
        rn = (data.get("registration_number") or "").strip()
        if rn:
            valid_data.append(data)

    if not valid_data:
        return

    def _op() -> None:
        """使用 INSERT OR REPLACE 批量插入/更新。

        - registration_number 作为主键/唯一键时，OR REPLACE 会在冲突时用新行替换旧行
        - is_parsed 始终写入 1
        - created_at / updated_at 由数据库使用 CURRENT_TIMESTAMP 填充
        """
        cols = ", ".join(["registration_number"] + CDE_TRIALS_DATA_FIELDS + ["is_parsed", "created_at", "updated_at"])
        # 占位符：registration_number(1) + CDE_TRIALS_DATA_FIELDS(N) + is_parsed(1) + created_at/updated_at 用 CURRENT_TIMESTAMP
        ph = ", ".join(["?"] * (1 + len(CDE_TRIALS_DATA_FIELDS) + 1)) + ", CURRENT_TIMESTAMP, CURRENT_TIMESTAMP"

        # 准备批量参数
        params_list = []
        for data in valid_data:
            rn = (data.get("registration_number") or "").strip()
            fp = _get_cde_trials_field_params(data)
            params_list.append((rn,) + fp + (1,))

        # 执行批量插入
        db.executemany(
            f"INSERT OR REPLACE INTO cde_trials ({cols}) VALUES ({ph})",
            params_list,
        )
        db.commit()

    retry_on_database_lock(_op, "批量插入或更新 cde_trials")
