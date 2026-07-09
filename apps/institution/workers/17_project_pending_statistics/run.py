"""机构待处理项目名称统计 run 模块.

步骤1: 加载配置和初始化
步骤2: 清空统计表
步骤3: 读取待处理分组
步骤4: 写入统计表
步骤5: 汇总结果
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from apps.cde_trial.utils.statistic_insert import replace_statistic_rows
from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from database import create_tables, get_session_local, init_db
from database.repositories.institution.trials_institution_project import TrialsInstitutionProjectRepository
from database.repositories.institution.trials_institution_project_pending_statistic import TrialInstitutionProjectPendingStatisticRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class InstitutionProjectPendingStatisticsConfig(DatabaseConfig):
    """[project_pending_statistics] 待处理机构名称统计配置."""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    batch_size: int = 1000
    top_region_limit: int = 30


class InstitutionProjectPendingStatisticsWorker(BaseWorker):
    """机构待处理项目名称统计 Worker."""

    SECTION: ClassVar[str] = "project_pending_statistics"

    def load_config(self) -> InstitutionProjectPendingStatisticsConfig:
        """加载 project_pending_statistics 节点配置.

        Returns:
            解析后的 ``InstitutionProjectPendingStatisticsConfig`` 实例.
        """
        db_cfg = load_database_config(self.config, self.logger)  # 加载机构库公共数据库配置
        name = self.config.get(self.section, "name", fallback="待处理机构名称统计")
        log_filename = self.config.get(
            self.section,
            "log_filename",
            fallback="institution.project_pending_statistics.log",
        )
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        batch_size = self.config.getint(self.section, "batch_size", fallback=1000)
        top_region_limit = self.config.getint(self.section, "top_region_limit", fallback=30)
        return InstitutionProjectPendingStatisticsConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            batch_size=max(1, batch_size),
            top_region_limit=max(1, top_region_limit),
        )

    def _execute_steps(self) -> dict[str, Any]:
        """全量重算待处理机构名称统计表.

        Returns:
            汇总后的任务结果字典.
        """
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()  # 读取统计 worker 配置
            if not cfg.enabled:  # 未启用则直接返回
                self.logger.info("  当前任务未启用(enabled=False)，直接返回")
                return self.empty_result(ok=True)
            self.require_str(cfg.database_path, "database_path")
            init_db(cfg)  # 初始化机构库连接
            create_tables()  # 确保待处理统计表已创建

        with self.step(2, "清空统计表"):
            try:
                with get_session_local()() as session:
                    cleared = TrialInstitutionProjectPendingStatisticRepository(session).clear_all()  # 全量重算前清空旧统计
                self.logger.info("  已清空 trials_institution_project_pending_statistic，删除 {} 条", cleared)
            except Exception as exc:
                raise DatabaseError("清空待处理机构名称统计表失败", context={"database_path": cfg.database_path}, cause=exc) from exc

        with self.step(3, "读取待处理分组"):
            try:
                with get_session_local()() as session:
                    stats = TrialsInstitutionProjectRepository(session).list_pending_statistic_groups(  # 聚合 is_manual=0 的 clean_name 待处理池
                        top_region_limit=cfg.top_region_limit,
                    )
            except Exception as exc:
                raise DatabaseError("读取待处理机构名称分组失败", context={"database_path": cfg.database_path}, cause=exc) from exc
            if not stats:  # 无待处理数据则返回成功
                self.logger.warning("  无待处理机构名称统计数据，跳过写入")
                return self.empty_result(ok=True)
            self.logger.info("  待处理机构名称分组数: {}", len(stats))

        with self.step(4, "写入统计表"):
            with get_session_local()() as session:
                repo = TrialInstitutionProjectPendingStatisticRepository(session)
                inserted, errors = replace_statistic_rows(  # 分批写入统计结果，失败时记录可读原因
                    repo,
                    stats,
                    batch_size=cfg.batch_size,
                    logger=self.logger,
                )

        with self.step(5, "汇总结果", end_division=False):
            self.logger.info("  写入统计记录数: {}，错误数: {}", inserted, errors)

        return self.make_result(len(stats), inserted, 0, errors)


if __name__ == "__main__":
    InstitutionProjectPendingStatisticsWorker.main()
