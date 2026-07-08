"""CDE 试验机构维度统计 run 模块。

步骤1: 加载配置和初始化
步骤2: 清空统计表
步骤3: 读取机构明细
步骤4: 聚合统计
步骤5: 写入统计表
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from apps.cde_trial.utils.statistic_insert import replace_statistic_rows
from apps.institution.utils.institution_entity_statistic import aggregate_institution_statistics
from common.base_worker import BaseWorker
from database import get_session_local, init_db
from database.repositories.cde_trial.cde_trial_institution import CDETrialInstitutionRepository
from database.repositories.cde_trial.cde_trial_institution_statistic import CDETrialInstitutionStatisticRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class CdeTrialInstitutionStatisticsConfig(DatabaseConfig):
    """[cde_trial_institution_statistics] 机构维度统计配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    batch_size: int = 500


class CdeTrialInstitutionStatisticsWorker(BaseWorker):
    """CDE 试验机构维度统计 Worker。"""

    SECTION: ClassVar[str] = "cde_trial_institution_statistics"

    def load_config(self) -> Any:
        """读取 [cde_trial_institution_statistics] 配置并合并数据库连接参数。"""
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="机构统计")
        log_filename = self.config.get(
            self.section,
            "log_filename",
            fallback="institution.cde_trial_institution_statistics.log",
        )
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        batch_size = self.config.getint(self.section, "batch_size", fallback=500)
        return CdeTrialInstitutionStatisticsConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            batch_size=max(1, batch_size),
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤读取明细、聚合统计并写入统计表。"""
        with self.step(1, "加载配置和初始化"):
            cfg: CdeTrialInstitutionStatisticsConfig = self.load_config_safe()
            cfg.database_path = self.require_str(
                self.config.get("institution", "cde_trial_db_path", fallback=""),
                "cde_trial_db_path",
            )

        with self.step(2, "清空统计表"):
            init_db(cfg)
            with get_session_local()() as session:
                CDETrialInstitutionStatisticRepository(session).clear_all()
            self.logger.info("  已清空 cde_trial_institution_statistic")

        with self.step(3, "读取机构明细"):
            with get_session_local()() as session:
                rows = CDETrialInstitutionRepository(session).list_all_for_entity_statistics()
            if not rows:
                self.logger.warning("  无机构明细，跳过")
                return self.empty_result(ok=True)
            self.logger.info("  机构明细条数: {}", len(rows))

        with self.step(4, "聚合统计"):
            stats = aggregate_institution_statistics(rows)
            self.logger.info("  统计主体数: {}", len(stats))

        with self.step(5, "写入统计表", end_division=False):
            with get_session_local()() as session:
                repo = CDETrialInstitutionStatisticRepository(session)
                inserted, errors = replace_statistic_rows(
                    repo,
                    stats,
                    batch_size=cfg.batch_size,
                    logger=self.logger,
                )

        return self.make_result(len(stats), inserted, 0, errors)


if __name__ == "__main__":
    CdeTrialInstitutionStatisticsWorker.main()
