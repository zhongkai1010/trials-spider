"""申办方维度试验统计 run 模块。

步骤1: 加载配置和初始化
步骤2: 读取申办方明细
步骤3: 聚合统计
步骤4: 写入统计表
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any, ClassVar

from apps.cde_trial.utils.entity_dimension_statistic import (
    CALC_VERSION,
    empty_dimension_counts,
    increment_dimension_counts,
    normalize_dimension_text,
    parse_date_value,
    resolve_entity_group_key,
)
from common.base_worker import BaseWorker
from database import get_session_local, init_db
from database.repositories.cde_trial_sponsor import CDETrialSponsorRepository
from database.repositories.cde_trial_sponsor_statistic import CDETrialSponsorStatisticRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class SponsorStatisticsConfig(DatabaseConfig):
    """[sponsor_statistics] 申办方维度统计配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    batch_size: int = 500


class SponsorStatisticsWorker(BaseWorker):
    """申办方维度试验统计 Worker。"""

    SECTION: ClassVar[str] = "sponsor_statistics"

    def load_config(self) -> Any:
        """读取 [sponsor_statistics] 配置并合并数据库连接参数。"""
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="申办方统计")
        log_filename = self.config.get(self.section, "log_filename", fallback="cde_sponsor_statistics.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        batch_size = self.config.getint(self.section, "batch_size", fallback=500)
        return SponsorStatisticsConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            batch_size=max(1, batch_size),
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤读取明细、聚合统计并写入统计表。"""
        with self.step(1, "加载配置和初始化"):
            cfg: SponsorStatisticsConfig = self.load_config_safe()

        with self.step(2, "读取申办方明细"):
            init_db(cfg)
            with get_session_local()() as session:
                rows = CDETrialSponsorRepository(session).list_all_for_entity_statistics()
            if not rows:
                self.logger.warning("  无申办方明细，跳过")
                return self.empty_result(ok=True)
            self.logger.info("  申办方明细条数: {}", len(rows))

        with self.step(3, "聚合统计"):
            stats = _aggregate_sponsor_statistics(rows)
            self.logger.info("  统计主体数: {}", len(stats))

        with self.step(4, "写入统计表", end_division=False):
            init_db(cfg)
            with get_session_local()() as session:
                inserted, errors = CDETrialSponsorStatisticRepository(session).replace_all(
                    stats,
                    batch_size=cfg.batch_size,
                )
            if errors:
                self.logger.warning("  写入失败条数: {}", errors)

        return self.make_result(len(stats), inserted, 0, errors)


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


def _aggregate_sponsor_statistics(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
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


if __name__ == "__main__":
    SponsorStatisticsWorker.main()
