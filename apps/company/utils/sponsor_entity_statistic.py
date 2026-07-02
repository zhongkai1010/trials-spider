"""申办方维度试验统计聚合逻辑。

供 ``company/workers/13_cde_trial_sponsor_statistics`` Worker 复用：按清洗名称分组、登记号去重并累计维度计数。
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
class _SponsorTrialBucket:
    """单个登记号在申办方主体下的去重桶。"""

    first_public_info_date: date | None = None
    dimension_row: dict[str, Any] = field(default_factory=dict)


@dataclass
class _SponsorGroupAccumulator:
    """单个申办方统计主体的聚合状态。"""

    group_key: str
    fallback_name_used: int
    name_counter: Counter[str] = field(default_factory=Counter)
    raw_names: set[str] = field(default_factory=set)
    trials: dict[str, _SponsorTrialBucket] = field(default_factory=dict)

    def add_row(self, *, registration_number: str, sponsor_name: str, row: dict[str, Any]) -> None:
        """将一条申办方明细并入当前统计主体。"""
        reg = (registration_number or "").strip()
        if not reg:
            return
        if sponsor_name and sponsor_name != "未填写":
            self.raw_names.add(sponsor_name)
            self.name_counter[sponsor_name] += 1
        bucket = self.trials.get(reg)
        if bucket is None:
            self.trials[reg] = _SponsorTrialBucket(
                first_public_info_date=parse_date_value(row.get("first_public_info_date")),
                dimension_row=dict(row),
            )
            return
        parsed_date = parse_date_value(row.get("first_public_info_date"))
        if parsed_date is not None:
            if bucket.first_public_info_date is None:
                bucket.first_public_info_date = parsed_date
            else:
                bucket.first_public_info_date = min(bucket.first_public_info_date, parsed_date)

    def to_stat_row(self) -> dict[str, Any]:
        """将聚合状态转换为统计表写入行。"""
        counts = empty_dimension_counts()
        dates: list[date] = []
        for bucket in self.trials.values():
            if bucket.first_public_info_date is not None:
                dates.append(bucket.first_public_info_date)
            increment_dimension_counts(counts, bucket.dimension_row)
        sponsor_name = self.name_counter.most_common(1)[0][0] if self.name_counter else self.group_key
        return {
            "sponsor_clean_name": self.group_key,
            "sponsor_name": sponsor_name,
            "raw_sponsor_name_count": len(self.raw_names),
            "fallback_name_used": self.fallback_name_used,
            "trial_count": len(self.trials),
            "first_public_info_date_min": min(dates) if dates else None,
            "first_public_info_date_max": max(dates) if dates else None,
            "calc_version": CALC_VERSION,
            **counts,
        }


def aggregate_sponsor_statistics(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按申办方清洗名称聚合明细并生成统计行。

    处理流程：
    1. 逐条明细解析统计主体键（清洗名称优先，空则兜底原始名称）。
    2. 按登记号去重，累计维度计数与首次公示日期范围。
    3. 输出 ``cde_trial_sponsor_statistic`` 表可写入的字典列表。

    Args:
        rows: 申办方明细记录列表。

    Returns:
        统计结果行列表。
    """
    groups: dict[str, _SponsorGroupAccumulator] = {}
    for row in rows:
        group_key, fallback = resolve_entity_group_key(row.get("clean_name"), row.get("name"))
        if not group_key:
            continue
        acc = groups.get(group_key)
        if acc is None:
            acc = _SponsorGroupAccumulator(group_key=group_key, fallback_name_used=fallback)
            groups[group_key] = acc
        acc.add_row(
            registration_number=str(row.get("registration_number") or ""),
            sponsor_name=normalize_dimension_text(row.get("name")),
            row=row,
        )
    return [acc.to_stat_row() for acc in groups.values()]


_REGION_FIELD_NAMES: tuple[str, ...] = ("country", "province", "city", "district")


def _region_completeness_score(region: dict[str, str | None]) -> int:
    """地区字段非空数量，用于同一 clean_name 多行时择优。"""
    return sum(1 for name in _REGION_FIELD_NAMES if (region.get(name) or "").strip())


def build_company_region_by_clean_name(rows: list[dict[str, Any]]) -> dict[str, dict[str, str | None]]:
    """将标准企业地区行列表转为 clean_name -> 地区字段映射。"""
    result: dict[str, dict[str, str | None]] = {}
    for row in rows:
        clean_name = (row.get("clean_name") or "").strip()
        if not clean_name:
            continue
        region = {
            "country": row.get("country"),
            "province": row.get("province"),
            "city": row.get("city"),
            "district": row.get("district"),
        }
        existing = result.get(clean_name)
        if existing is None or _region_completeness_score(region) > _region_completeness_score(existing):
            result[clean_name] = region
    return result


def enrich_sponsor_statistics_with_company_regions(
    stats: list[dict[str, Any]],
    region_by_clean_name: dict[str, dict[str, str | None]],
) -> list[dict[str, Any]]:
    """按 sponsor_clean_name 匹配标准企业 clean_name，回填地区字段。"""
    for row in stats:
        region = region_by_clean_name.get((row.get("sponsor_clean_name") or "").strip())
        if region:
            row.update(region)
        else:
            for name in _REGION_FIELD_NAMES:
                row.setdefault(name, None)
    return stats
