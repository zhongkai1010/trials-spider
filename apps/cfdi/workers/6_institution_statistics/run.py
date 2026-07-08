"""CFDI 机构统计 run 模块。

步骤1: 加载配置和初始化
步骤2: 统计机构数量
步骤3: 重算机构专业与研究者数量
步骤4: 汇总结果
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from database import session_scope
from database.repositories.cfdi.cfdi_institution import CFDIInstitutionRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class InstitutionStatisticsConfig(DatabaseConfig):
    """[institution_statistics] 机构统计配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True


class InstitutionStatisticsWorker(BaseWorker):
    """机构统计 Worker：重算 cfdi_institution 专业数与研究者数。"""

    SECTION: ClassVar[str] = "institution_statistics"

    def load_config(self) -> Any:
        """加载 institution_statistics 节点配置。

        Returns:
            解析后的 ``InstitutionStatisticsConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="机构统计")
        log_filename = self.config.get(self.section, "log_filename", fallback="cfdi_institution_statistics.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
        return InstitutionStatisticsConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行机构统计重算。

        Returns:
            含 total、inserted、skipped、error 的标准结果。
        """
        with self.step(1, "加载配置和初始化"):
            # 加载数据库路径等运行配置
            cfg = self.load_config_safe()

        with self.step(2, "统计机构数量"):
            # 统计本次需要刷新统计字段的机构总量
            total_count = self._count_institutions(cfg)
            if total_count == 0:
                self.logger.info("  没有需要统计的机构记录")
            else:
                self.logger.info("  待统计机构记录数: {}", total_count)

        if total_count == 0:
            return self.empty_result(ok=True)

        with self.step(3, "重算机构专业与研究者数量"):
            # 根据研究者明细表重算机构主表统计字段
            updated_count = self._refresh_institution_counts(cfg)
            self.logger.info("  机构统计字段更新完成: {}", updated_count)

        with self.step(4, "汇总结果", end_division=False):
            self.logger.info("  总机构数: {}", total_count)
            self.logger.info("  更新机构数: {}", updated_count)

        return self.make_result(total_count, updated_count, 0, 0)

    def _count_institutions(self, cfg: InstitutionStatisticsConfig) -> int:
        """统计可刷新统计字段的机构总数。

        Args:
            cfg: 含数据库路径的配置。

        Returns:
            机构记录总数。
        """
        try:
            # 打开 CFDI SQLite 会话读取机构总数
            with session_scope(cfg) as session:
                repo = CFDIInstitutionRepository(session)
                return repo.count_institutions_for_statistics()
        except Exception as exc:
            raise DatabaseError(
                "统计机构数量失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc

    def _refresh_institution_counts(self, cfg: InstitutionStatisticsConfig) -> int:
        """重算机构表的专业数与研究者数。

        Args:
            cfg: 含数据库路径的配置。

        Returns:
            更新机构行数。
        """
        try:
            # 打开 CFDI SQLite 会话批量刷新机构统计字段
            with session_scope(cfg) as session:
                repo = CFDIInstitutionRepository(session)
                return repo.refresh_all_institution_extract_counts()
        except Exception as exc:
            raise DatabaseError(
                "重算机构统计失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc


if __name__ == "__main__":
    InstitutionStatisticsWorker.main()
