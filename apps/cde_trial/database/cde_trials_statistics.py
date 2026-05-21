"""cde_trials_statistics 表：按 registration_number upsert 单个试验的统计指标计算结果。"""

from __future__ import annotations

from typing import Any, Dict, Optional

from common.database import SQLiteClient


def upsert_cde_trials_statistics(
    db: SQLiteClient,
    data: Dict[str, Any],
    *,
    commit: bool = True,
) -> None:
    """按 ``registration_number`` upsert 一条统计指标记录。

    同一登记号重复写入时，后写入的指标值会覆盖已有行。

    Args:
        db: SQLite 客户端。
        data: 统计指标字典，键与表列名对应。
        commit: 是否在语句后提交。
    """
    reg = (data.get("registration_number") or "").strip()
    if not reg:
        return

    columns = [
        "registration_number",
        "enrollment_completion_rate_domestic",
        "enrollment_completion_rate_foreign",
        "enrollment_completion_rate_overall",
        "domestic_contribution_rate",
        "enrollment_speed_domestic",
        "enrollment_speed_foreign",
        "avg_enrollment_per_center_domestic",
        "avg_enrollment_per_center_foreign",
        "trial_total_duration_days",
        "startup_time_days",
        "recruitment_period_days",
        "followup_period_days",
        "trial_phase",
        "design_type",
        "randomization",
        "blinding",
        "trial_scope",
        "has_dmc",
        "has_insurance",
        "primary_endpoint_count",
        "secondary_endpoint_count",
        "inclusion_criteria_count",
        "exclusion_criteria_count",
        "criteria_total_count",
        "gender_requirement",
        "age_requirement",
        "allows_healthy_volunteers",
        "participating_center_count",
        "domestic_center_count",
        "foreign_center_count",
        "pi_count",
        "drug_type",
        "test_drug_count",
        "control_drug_count",
        "is_combined_medication",
        "trial_status",
        "has_results_summary",
        "is_terminated_early",
        "enrollment_efficiency_index",
        "domestic_contribution_index",
        "complexity_index",
        "calc_version",
    ]

    params = [reg]
    for col in columns[1:]:  # 跳过 registration_number
        params.append(data.get(col))

    cols_str = ", ".join(columns)
    placeholders = ", ".join(["?"] * len(columns))

    set_parts = [f"{col} = excluded.{col}" for col in columns[1:]]
    set_parts.append("updated_at = CURRENT_TIMESTAMP")
    set_clause = ", ".join(set_parts)

    sql = (
        f"INSERT INTO cde_trials_statistics ({cols_str}) VALUES ({placeholders}) "
        f"ON CONFLICT(registration_number) DO UPDATE SET {set_clause}"
    )

    if commit:
        db.execute_and_commit(sql, params)
    else:
        db.execute(sql, params)
