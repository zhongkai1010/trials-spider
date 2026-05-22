"""cde_trials_statistics -- Repository

试验统计指标按 registration_number 唯一 upsert。

"""

from __future__ import annotations

from typing import Any, Dict

from databse.models import CDETrialStatistic
from databse.repositories.base import BaseRepository

_STATISTICS_FIELDS = frozenset(
    {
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
    }
)


class CDETrialsStatisticsRepository(BaseRepository[CDETrialStatistic]):
    model = CDETrialStatistic

    def upsert_row(self, data: Dict[str, Any], *, commit: bool = True) -> None:
        """按 registration_number upsert 一行统计指标。

        Args:
            data: 统计字段字典，须含 registration_number。
            commit: 是否自动提交，默认 True。
        """
        reg = (data.get("registration_number") or "").strip()
        if not reg:
            return
        row = {k: data[k] for k in _STATISTICS_FIELDS if k in data}
        row["registration_number"] = reg
        self.batch_upsert([row], unique_keys=["registration_number"], commit=commit)
