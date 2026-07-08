"""CDE 试验申办方维度统计 run 模块。

对 ``cde_trial_sponsor`` 明细按清洗名称聚合试验维度计数，
匹配 ``trials_company`` 地区信息，全量写入 ``cde_trial_sponsor_statistic``。

统计口径:
    - total:    聚合后的统计主体数
    - inserted: 成功写入统计表的行数
    - skipped:  本 Worker 固定为 0
    - error:    写入失败条数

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
from database import get_session_local, init_db, session_scope
from database.repositories.cde_trial.cde_trial_sponsor import CDETrialSponsorRepository
from database.repositories.cde_trial.cde_trial_sponsor_statistic import CDETrialSponsorStatisticRepository
from database.repositories.company.trials_company import TrialCompanyRepository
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

    # region 顶层：配置加载
    def load_config(self) -> CdeTrialSponsorStatisticsConfig:
        """读取 [cde_trial_sponsor_statistics] 配置并合并数据库连接参数。

        Returns:
            解析后的申办方维度统计配置。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="申办方统计")
        log_filename = self.config.get(
            self.section,
            "log_filename",
            fallback="company.cde_trial_sponsor_statistics.log",
        )
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        batch_size = self.config.getint(self.section, "batch_size", fallback=500)
        if self.logger:  # 配置解析完成后输出关键运行参数
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  批量写入条数: {}", max(1, batch_size))
        return CdeTrialSponsorStatisticsConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            batch_size=max(1, batch_size),
        )

    # endregion

    # region 高层：步骤编排
    def _execute_steps(self) -> dict[str, Any]:
        """按步骤读取明细、聚合统计并写入统计表。

        处理流程：
        1. 加载配置，主库指向 CDE 试验库，保留企业标准库路径。
        2. 清空 ``cde_trial_sponsor_statistic`` 旧结果。
        3. 从企业库加载 clean_name 地区映射。
        4. 读取申办方明细；无数据则提前结束。
        5. 聚合统计并按标准企业回填地区字段。
        6. 全量写入统计表并汇总结果。

        Returns:
            含 total、inserted、skipped、error 等键的统计字典。
        """
        with self.step(1, "加载配置和初始化"):
            cfg: CdeTrialSponsorStatisticsConfig = self.load_config_safe()
            company_db_path = self.require_str(cfg.database_path, "database_path")  # 企业标准库（trials_company）
            cfg.database_path = self.require_str(
                self.config.get("company", "cde_trial_db_path", fallback=""),
                "cde_trial_db_path",
            )
            init_db(cfg)  # 主库指向 CDE 试验库（cde_trial_sponsor / cde_trial_sponsor_statistic）

        with self.step(2, "清空统计表"):
            with get_session_local()() as session:
                CDETrialSponsorStatisticRepository(session).clear_all()  # 全量重算前先清空旧统计
            self.logger.info("  已清空 cde_trial_sponsor_statistic")

        with self.step(3, "加载标准企业地区信息"):
            company_cfg = replace(cfg, database_path=company_db_path)  # 临时切换企业库，不污染主库连接
            with session_scope(company_cfg) as session:
                company_rows = TrialCompanyRepository(session).list_clean_name_region_rows()
            region_by_clean_name = build_company_region_by_clean_name(company_rows)  # 同一 clean_name 择优保留更完整地区
            self.logger.info("  标准企业地区映射数: {}", len(region_by_clean_name))

        with self.step(4, "读取申办方明细"):
            with get_session_local()() as session:
                rows = CDETrialSponsorRepository(session).list_all_for_entity_statistics()
            if not rows:  # 无明细时跳过后续聚合与写入
                self.logger.warning("  无申办方明细，跳过")
                return self.empty_result(ok=True)
            self.logger.info("  申办方明细条数: {}", len(rows))

        with self.step(5, "聚合统计并回填地区"):
            stats = aggregate_sponsor_statistics(rows)  # 按清洗名称分组，登记号去重累计维度计数
            enrich_sponsor_statistics_with_company_regions(stats, region_by_clean_name)  # 回填 country/province/city/district
            self.logger.info("  统计主体数: {}", len(stats))

        with self.step(6, "写入统计表", end_division=False):
            with get_session_local()() as session:
                repo = CDETrialSponsorStatisticRepository(session)
                inserted, errors = replace_statistic_rows(
                    repo,
                    stats,
                    batch_size=cfg.batch_size,
                    logger=self.logger,
                )  # 全量替换写入；失败时由辅助函数记录条数与原因

        return self.make_result(len(stats), inserted, 0, errors)

    # endregion


if __name__ == "__main__":
    CdeTrialSponsorStatisticsWorker.main()
