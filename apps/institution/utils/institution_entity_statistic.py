"""机构维度试验统计聚合逻辑。

供 ``institution/workers/15_cde_trial_institution_statistics`` Worker 复用：按清洗名称分组、登记号去重并累计维度计数。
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
class _InstitutionTrialBucket:
    """单个登记号在机构主体下的去重桶。"""

    first_public_info_date: date | None = None
    is_lead_unit: int = 0
    dimension_row: dict[str, Any] = field(default_factory=dict)


@dataclass
class _InstitutionGroupAccumulator:
    """单个机构统计主体的聚合状态。"""

    group_key: str
    fallback_name_used: int
    name_counter: Counter[str] = field(default_factory=Counter)
    raw_names: set[str] = field(default_factory=set)
    trials: dict[str, _InstitutionTrialBucket] = field(default_factory=dict)

    def add_row(self, *, registration_number: str, institution_name: str, is_lead_unit: int, row: dict[str, Any]) -> None:
        """将一条机构明细并入当前统计主体。"""
        reg = (registration_number or "").strip()
        if not reg:
            return
        if institution_name and institution_name != "未填写":
            self.raw_names.add(institution_name)
            self.name_counter[institution_name] += 1
        bucket = self.trials.get(reg)
        if bucket is None:
            self.trials[reg] = _InstitutionTrialBucket(
                first_public_info_date=parse_date_value(row.get("first_public_info_date")),
                is_lead_unit=1 if is_lead_unit == 1 else 0,
                dimension_row=dict(row),
            )
            return
        parsed_date = parse_date_value(row.get("first_public_info_date"))
        if parsed_date is not None:
            if bucket.first_public_info_date is None:
                bucket.first_public_info_date = parsed_date
            else:
                bucket.first_public_info_date = min(bucket.first_public_info_date, parsed_date)
        if is_lead_unit == 1:
            bucket.is_lead_unit = 1

    def to_stat_row(self) -> dict[str, Any]:
        """将聚合状态转换为统计表写入行。"""
        counts = empty_dimension_counts()
        dates: list[date] = []
        lead_trial_count = 0
        for bucket in self.trials.values():
            if bucket.first_public_info_date is not None:
                dates.append(bucket.first_public_info_date)
            if bucket.is_lead_unit == 1:
                lead_trial_count += 1
            increment_dimension_counts(counts, bucket.dimension_row)
        institution_name = self.name_counter.most_common(1)[0][0] if self.name_counter else self.group_key
        return {
            "institution_clean_name": self.group_key,
            "institution_name": institution_name,
            "raw_institution_name_count": len(self.raw_names),
            "fallback_name_used": self.fallback_name_used,
            "trial_count": len(self.trials),
            "lead_trial_count": lead_trial_count,
            "first_public_info_date_min": min(dates) if dates else None,
            "first_public_info_date_max": max(dates) if dates else None,
            "calc_version": CALC_VERSION,
            **counts,
        }


def aggregate_institution_statistics(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按机构清洗名称聚合明细并生成统计行。

    处理流程：
    1. 逐条明细解析机构统计主体键（清洗名称优先，空则兜底原始名称）。
    2. 按登记号去重，累计维度计数、组长单位项目数与首次公示日期范围。
    3. 输出 ``cde_trial_institution_statistic`` 表可写入的字典列表。

    Args:
        rows: 机构明细记录列表。

    Returns:
        统计结果行列表。
    """
    groups: dict[str, _InstitutionGroupAccumulator] = {}
    for row in rows:
        group_key, fallback = resolve_entity_group_key(
            row.get("institution_clean_name"),
            row.get("institution_name"),
        )
        if not group_key:
            continue
        acc = groups.get(group_key)
        if acc is None:
            acc = _InstitutionGroupAccumulator(group_key=group_key, fallback_name_used=fallback)
            groups[group_key] = acc
        acc.add_row(
            registration_number=str(row.get("registration_number") or ""),
            institution_name=normalize_dimension_text(row.get("institution_name")),
            is_lead_unit=int(row.get("is_lead_unit") or 0),
            row=row,
        )
    return [acc.to_stat_row() for acc in groups.values()]
