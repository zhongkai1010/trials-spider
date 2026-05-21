"""cde_trials 表：插入、更新、统计与分页查询。"""

from typing import Any, Dict, List, Optional, Tuple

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


def count_unconfirmed_cde_trials(db: SQLiteClient) -> int:
    """统计 cde_trials 中 delete_status=0（未确认）的记录数。"""
    db.execute("SELECT COUNT(*) AS n FROM cde_trials WHERE delete_status = 0")
    row = db.fetchone()
    return int(row["n"] or 0) if row else 0


def fetch_registration_numbers_unconfirmed(db: SQLiteClient) -> list[str]:
    """获取 cde_trials 中 delete_status=0 的 registration_number 列表，按 registration_number 排序。

    用于 9_unregister：访问链接判断存在/已删除并更新 delete_status。
    """
    db.execute("SELECT registration_number FROM cde_trials WHERE delete_status = 0 ORDER BY registration_number")
    rows = db.fetchall()
    return [
        str(row["registration_number"]).strip()
        for row in rows
        if row["registration_number"] and str(row["registration_number"]).strip()
    ]


def update_delete_status(db: SQLiteClient, registration_number: str, status: int) -> None:
    """按 registration_number 更新 cde_trials 的 delete_status。status: 1=存在, 2=已删除。"""
    rn = (registration_number or "").strip()
    if not rn:
        return

    def _op() -> None:
        db.execute(
            "UPDATE cde_trials SET delete_status = ?, updated_at = CURRENT_TIMESTAMP WHERE registration_number = ?",
            (status, rn),
        )
        db.commit()

    retry_on_database_lock(_op, "更新 cde_trials delete_status")


def update_delete_status_batch(db: SQLiteClient, updates: List[Tuple[str, int]]) -> None:
    """批量按 registration_number 更新 cde_trials 的 delete_status。updates: [(registration_number, status), ...]。"""
    if not updates:
        return

    def _op() -> None:
        for rn, status in updates:
            rn = (rn or "").strip()
            if rn:
                db.execute(
                    "UPDATE cde_trials SET delete_status = ?, updated_at = CURRENT_TIMESTAMP "
                    "WHERE registration_number = ?",
                    (status, rn),
                )
        db.commit()

    retry_on_database_lock(_op, "批量更新 cde_trials delete_status")


# 与 utils.compare.COMPARE_FIELDS 对齐，用于按注册号查询以与 HTML 解析结果比对
CDE_TRIALS_COMPARE_FIELDS: List[str] = [
    "related_registration_number",
    "former_name",
    "popular_title",
    "latest_protocol_version",
    "version_date",
    "contact_name",
    "contact_landline",
    "contact_mobile",
    "contact_email",
    "contact_address",
    "contact_zip_code",
    "inclusion_criteria",
    "exclusion_criteria",
    "insurance_for_subjects",
    "principal_investigator_info",
    "participating_institutions_info",
    "trial_status",
    "current_enrollment_domestic",
    "current_enrollment_foreign",
]


def fetch_cde_trial_for_compare(
    db: SQLiteClient,
    registration_number: str,
) -> Optional[Tuple[Dict[str, Any], str]]:
    """按注册号查询一条 cde_trials，返回用于比较的字段字典及 updated_at。

    用于 8_compare：HTML 解析结果与库中数据比对，source_date 取 updated_at。

    Returns:
        (old_data, updated_at_str) 若存在且 is_parsed=1，否则 None。
    """
    cols = ", ".join(["updated_at"] + CDE_TRIALS_COMPARE_FIELDS)
    db.execute(
        f"SELECT {cols} FROM cde_trials WHERE registration_number = ? AND is_parsed = 1 LIMIT 1",
        (registration_number.strip(),),
    )
    row = db.fetchone()
    if not row:
        return None
    updated_at = row["updated_at"]
    if updated_at is None:
        updated_at = ""
    else:
        updated_at = str(updated_at).strip()
        # 只取日期部分（YYYY-MM-DD），去掉时间部分
        if len(updated_at) >= 10:
            updated_at = updated_at[:10]
    old_data = {k: row[k] for k in CDE_TRIALS_COMPARE_FIELDS}
    return (old_data, updated_at)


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


def fetch_parsed_cde_trials_drug_source_range(
    db: SQLiteClient,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """分页查询 ``cde_trials`` 中已解析记录的药物提取所需字段。

    用于 ``8_drug``：按 ``registration_number`` 排序，与 ``count_parsed_cde_trials`` 计数顺序一致。

    Args:
        db: SQLite 客户端。
        offset: ``LIMIT/OFFSET`` 中的偏移（从 0 起）。
        limit: 最大返回行数。

    Returns:
        每行为 ``registration_number``、``drug_name``、``drug_type``、``indication``、``test_drug`` 的字典列表。
    """
    db.execute(
        """SELECT registration_number, drug_name, drug_type, indication, test_drug
           FROM cde_trials WHERE is_parsed = 1 ORDER BY registration_number
           LIMIT ? OFFSET ?""",
        (limit, offset),
    )
    rows = db.fetchall()
    return [dict(r) for r in rows] if rows else []


def fetch_parsed_cde_trials_ethics_source_range(
    db: SQLiteClient,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """分页查询 ``cde_trials`` 中已解析记录的伦理委员会提取所需字段。

    用于 ``9_ethics``：按 ``registration_number`` 排序，与 ``count_parsed_cde_trials`` 计数顺序一致。

    Args:
        db: SQLite 客户端。
        offset: ``LIMIT/OFFSET`` 中的偏移（从 0 起）。
        limit: 最大返回行数。

    Returns:
        每行为 ``registration_number``、``ethics_committee_info`` 的字典列表。
    """
    db.execute(
        """SELECT registration_number, ethics_committee_info
           FROM cde_trials WHERE is_parsed = 1 ORDER BY registration_number
           LIMIT ? OFFSET ?""",
        (limit, offset),
    )
    rows = db.fetchall()
    return [dict(r) for r in rows] if rows else []


def fetch_parsed_cde_trials_statistics_source_range(
    db: SQLiteClient,
    offset: int,
    limit: int,
) -> List[Dict[str, Any]]:
    """分页查询 ``cde_trials`` 中已解析记录的统计计算所需字段。

    用于 ``10_statistics``：按 ``registration_number`` 排序，与 ``count_parsed_cde_trials`` 计数顺序一致。

    Args:
        db: SQLite 客户端。
        offset: ``LIMIT/OFFSET`` 中的偏移（从 0 起）。
        limit: 最大返回行数。

    Returns:
        每行包含统计计算所需全部字段的字典列表。
    """
    db.execute(
        """SELECT registration_number, drug_type, trial_phase, design_type,
                  randomization, blinding, trial_scope, gender, age,
                  healthy_volunteers, data_monitoring_committee, insurance_for_subjects,
                  combined_medication, trial_status, clinical_trial_results_summary,
                  inclusion_criteria, exclusion_criteria,
                  primary_endpoints, secondary_endpoints,
                  target_enrollment_domestic, target_enrollment_foreign,
                  total_actual_enrollment_domestic, total_actual_enrollment_foreign,
                  first_consent_date_domestic, first_consent_date_foreign,
                  first_enrollment_date_domestic, first_enrollment_date_foreign,
                  completion_date_domestic, completion_date_foreign
           FROM cde_trials WHERE is_parsed = 1 ORDER BY registration_number
           LIMIT ? OFFSET ?""",
        (limit, offset),
    )
    rows = db.fetchall()
    return [dict(r) for r in rows] if rows else []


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
        """使用 INSERT ... ON CONFLICT 简化插入/更新逻辑。

        - registration_number 作为唯一键/主键时, ON CONFLICT(registration_number) 触发更新
        - 新增时依赖表默认值将 delete_status 设置为 0
        - 更新时不修改 delete_status, 仅更新数据字段和 is_parsed, 并刷新 updated_at
        """
        cols = ["registration_number"] + CDE_TRIALS_DATA_FIELDS + ["is_parsed"]
        cols_str = ", ".join(cols)
        # 占位符：registration_number(1) + DATA_FIELDS(N) + is_parsed(1)
        ph = ", ".join(["?"] * (1 + len(CDE_TRIALS_DATA_FIELDS) + 1))
        params = (rn,) + fp + (1,)

        set_clauses = [f"{f} = excluded.{f}" for f in CDE_TRIALS_DATA_FIELDS]
        set_clauses.append("is_parsed = excluded.is_parsed")
        set_clauses.append("updated_at = CURRENT_TIMESTAMP")
        set_clause_str = ", ".join(set_clauses)

        sql = (
            f"INSERT INTO cde_trials ({cols_str}) VALUES ({ph}) "
            f"ON CONFLICT(registration_number) DO UPDATE SET {set_clause_str}"
        )
        db.execute_and_commit(sql, params)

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
        """使用 INSERT ... ON CONFLICT 批量插入/更新。

        - registration_number 作为唯一键/主键时, ON CONFLICT(registration_number) 触发更新
        - 新增时依赖表默认值将 delete_status 设置为 0
        - 更新时不修改 delete_status, 仅更新数据字段和 is_parsed, 并刷新 updated_at
        """
        cols = ["registration_number"] + CDE_TRIALS_DATA_FIELDS + ["is_parsed"]
        cols_str = ", ".join(cols)
        ph = ", ".join(["?"] * (1 + len(CDE_TRIALS_DATA_FIELDS) + 1))

        set_clauses = [f"{f} = excluded.{f}" for f in CDE_TRIALS_DATA_FIELDS]
        set_clauses.append("is_parsed = excluded.is_parsed")
        set_clauses.append("updated_at = CURRENT_TIMESTAMP")
        set_clause_str = ", ".join(set_clauses)

        params_list = []
        for data in valid_data:
            rn = (data.get("registration_number") or "").strip()
            fp = _get_cde_trials_field_params(data)
            params_list.append((rn,) + fp + (1,))

        sql = (
            f"INSERT INTO cde_trials ({cols_str}) VALUES ({ph}) "
            f"ON CONFLICT(registration_number) DO UPDATE SET {set_clause_str}"
        )
        db.executemany(sql, params_list)
        db.commit()

    retry_on_database_lock(_op, "批量插入或更新 cde_trials")
