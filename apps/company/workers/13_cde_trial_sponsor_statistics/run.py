"""CDE 试验申办方维度统计 run 模块。

步骤1: 加载配置和初始化
步骤2: 清空统计表
步骤3: 加载标准企业地区信息
步骤4: 读取申办方明细
步骤5: 聚合统计并回填地区
步骤6: 写入统计表
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Any, ClassVar

from apps.cde_trial.utils.statistic_insert import replace_statistic_rows
from apps.company.utils.sponsor_entity_statistic import (
    aggregate_sponsor_statistics,
    build_company_region_by_clean_name,
    enrich_sponsor_statistics_with_company_regions,
)
from common.base_worker import BaseWorker
from database import get_session_local, init_db
from database.repositories.cde_trial_sponsor import CDETrialSponsorRepository
from database.repositories.cde_trial_sponsor_statistic import CDETrialSponsorStatisticRepository
from database.repositories.trials_company import TrialCompanyRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class CdeTrialSponsorStatisticsConfig(DatabaseConfig):
    """[cde_trial_sponsor_statistics] 申办方维度统计配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    batch_size: int = 500


class CdeTrialSponsorStatisticsWorker(BaseWorker):
    """CDE 试验申办方维度统计 Worker。"""

    SECTION: ClassVar[str] = "cde_trial_sponsor_statistics"

    def load_config(self) -> Any:
        """读取 [cde_trial_sponsor_statistics] 配置并合并数据库连接参数。"""
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="申办方统计")
        log_filename = self.config.get(
            self.section,
            "log_filename",
            fallback="company.cde_trial_sponsor_statistics.log",
        )
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        batch_size = self.config.getint(self.section, "batch_size", fallback=500)
        return CdeTrialSponsorStatisticsConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            batch_size=max(1, batch_size),
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤读取明细、聚合统计并写入统计表。"""
        with self.step(1, "加载配置和初始化"):
            cfg: CdeTrialSponsorStatisticsConfig = self.load_config_safe()
            company_db_path = cfg.database_path
            cfg.database_path = self.require_str(
                self.config.get("company", "cde_trial_db_path", fallback=""),
                "cde_trial_db_path",
            )

        with self.step(2, "清空统计表"):
            init_db(cfg)
            with get_session_local()() as session:
                CDETrialSponsorStatisticRepository(session).clear_all()
            self.logger.info("  已清空 cde_trial_sponsor_statistic")

        with self.step(3, "加载标准企业地区信息"):
            company_cfg = replace(cfg, database_path=company_db_path)
            init_db(company_cfg)
            with get_session_local()() as session:
                company_rows = TrialCompanyRepository(session).list_clean_name_region_rows()
            region_by_clean_name = build_company_region_by_clean_name(company_rows)
            init_db(cfg)
            self.logger.info("  标准企业地区映射数: {}", len(region_by_clean_name))

        with self.step(4, "读取申办方明细"):
            with get_session_local()() as session:
                rows = CDETrialSponsorRepository(session).list_all_for_entity_statistics()
            if not rows:
                self.logger.warning("  无申办方明细，跳过")
                return self.empty_result(ok=True)
            self.logger.info("  申办方明细条数: {}", len(rows))

        with self.step(5, "聚合统计并回填地区"):
            stats = aggregate_sponsor_statistics(rows)
            enrich_sponsor_statistics_with_company_regions(stats, region_by_clean_name)
            self.logger.info("  统计主体数: {}", len(stats))

        with self.step(6, "写入统计表", end_division=False):
            with get_session_local()() as session:
                repo = CDETrialSponsorStatisticRepository(session)
                inserted, errors = replace_statistic_rows(
                    repo,
                    stats,
                    batch_size=cfg.batch_size,
                    logger=self.logger,
                )

        return self.make_result(len(stats), inserted, 0, errors)


if __name__ == "__main__":
    CdeTrialSponsorStatisticsWorker.main()
