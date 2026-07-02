"""研究者维度试验统计聚合逻辑。

供 ``investigator/workers/13_cde_trial_investigator_statistics`` Worker 复用：按研究者+机构组合分组、登记号去重并累计维度计数。
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from apps.cde_trial.utils.entity_dimension_statistic import (
    CALC_VERSION,
    empty_dimension_counts,
    increment_dimension_counts,
    normalize_dimension_text,
    parse_date_value,
    resolve_entity_group_key,
)


@dataclass
class _InvestigatorTrialBucket:
    """单个登记号在研究者主体下的去重桶。"""

    first_public_info_date: date | None = None
    is_principal_investigator: int = 0
    dimension_row: dict[str, Any] = field(default_factory=dict)


@dataclass
class _InvestigatorGroupAccumulator:
    """单个研究者+机构组合统计主体的聚合状态。"""

    investigator_clean_name: str
    institution_clean_name: str
    investigator_fallback_name_used: int
    institution_fallback_name_used: int
    investigator_name_counter: Counter[str] = field(default_factory=Counter)
    institution_name_counter: Counter[str] = field(default_factory=Counter)
    raw_investigator_names: set[str] = field(default_factory=set)
    raw_institution_names: set[str] = field(default_factory=set)
    trials: dict[str, _InvestigatorTrialBucket] = field(default_factory=dict)

    def add_row(
        self,
        *,
        registration_number: str,
        investigator_name: str,
        institution_name: str,
        is_principal_investigator: int,
        row: dict[str, Any],
    ) -> None:
        """将一条研究者明细并入当前统计主体。"""
        reg = (registration_number or "").strip()
        if not reg:
            return
        if investigator_name and investigator_name != "未填写":
            self.raw_investigator_names.add(investigator_name)
            self.investigator_name_counter[investigator_name] += 1
        if institution_name and institution_name != "未填写":
            self.raw_institution_names.add(institution_name)
            self.institution_name_counter[institution_name] += 1
        bucket = self.trials.get(reg)
        if bucket is None:
            self.trials[reg] = _InvestigatorTrialBucket(
                first_public_info_date=parse_date_value(row.get("first_public_info_date")),
                is_principal_investigator=1 if is_principal_investigator == 1 else 0,
                dimension_row=dict(row),
            )
            return
        parsed_date = parse_date_value(row.get("first_public_info_date"))
        if parsed_date is not None:
            if bucket.first_public_info_date is None:
                bucket.first_public_info_date = parsed_date
            else:
                bucket.first_public_info_date = min(bucket.first_public_info_date, parsed_date)
        if is_principal_investigator == 1:
            bucket.is_principal_investigator = 1

    def to_stat_row(self) -> dict[str, Any]:
        """将聚合状态转换为统计表写入行。"""
        counts = empty_dimension_counts()
        dates: list[date] = []
        principal_trial_count = 0
        for bucket in self.trials.values():
            if bucket.first_public_info_date is not None:
                dates.append(bucket.first_public_info_date)
            if bucket.is_principal_investigator == 1:
                principal_trial_count += 1
            increment_dimension_counts(counts, bucket.dimension_row)
        investigator_name = (
            self.investigator_name_counter.most_common(1)[0][0]
            if self.investigator_name_counter
            else self.investigator_clean_name
        )
        institution_name = (
            self.institution_name_counter.most_common(1)[0][0]
            if self.institution_name_counter
            else self.institution_clean_name
        )
        return {
            "investigator_clean_name": self.investigator_clean_name,
            "investigator_name": investigator_name,
            "institution_clean_name": self.institution_clean_name,
            "institution_name": institution_name,
            "raw_investigator_name_count": len(self.raw_investigator_names),
            "raw_institution_name_count": len(self.raw_institution_names),
            "investigator_fallback_name_used": self.investigator_fallback_name_used,
            "institution_fallback_name_used": self.institution_fallback_name_used,
            "trial_count": len(self.trials),
            "principal_trial_count": principal_trial_count,
            "first_public_info_date_min": min(dates) if dates else None,
            "first_public_info_date_max": max(dates) if dates else None,
            "calc_version": CALC_VERSION,
            **counts,
        }


def aggregate_investigator_statistics(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按研究者+机构组合聚合明细并生成统计行。

    处理流程：
    1. 逐条明细分别解析研究者与机构的统计主体键。
    2. 以「研究者清洗名称 + 机构清洗名称」为组合键，按登记号去重累计维度计数。
    3. 输出 ``cde_trial_investigator_statistic`` 表可写入的字典列表。

    Args:
        rows: 研究者明细记录列表。

    Returns:
        统计结果行列表。
    """
    groups: dict[tuple[str, int, str, int], _InvestigatorGroupAccumulator] = {}
    for row in rows:
        inv_key, inv_fallback = resolve_entity_group_key(row.get("clean_name"), row.get("name"))
        inst_key, inst_fallback = resolve_entity_group_key(row.get("institution_clean_name"), row.get("institution_name"))
        if not inv_key or not inst_key:
            continue
        composite = (inv_key, inv_fallback, inst_key, inst_fallback)
        acc = groups.get(composite)
        if acc is None:
            acc = _InvestigatorGroupAccumulator(
                investigator_clean_name=inv_key,
                institution_clean_name=inst_key,
                investigator_fallback_name_used=inv_fallback,
                institution_fallback_name_used=inst_fallback,
            )
            groups[composite] = acc
        acc.add_row(
            registration_number=str(row.get("registration_number") or ""),
            investigator_name=normalize_dimension_text(row.get("name")),
            institution_name=normalize_dimension_text(row.get("institution_name")),
            is_principal_investigator=int(row.get("is_principal_investigator") or 0),
            row=row,
        )
    return [acc.to_stat_row() for acc in groups.values()]
