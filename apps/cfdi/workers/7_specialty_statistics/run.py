"""CFDI 专业统计 run 模块。

步骤1: 加载配置和初始化
步骤2: 读取专业目录
步骤3: 重算专业机构与研究者数量
步骤4: 汇总结果
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from common.base_worker import BaseWorker
from common.exceptions import DatabaseError
from database import session_scope
from database.models import CFDISpecialty
from database.repositories.cfdi.cfdi_specialty import CFDISpecialtyRepository
from database.types import DatabaseConfig
from database.utils import load_database_config


@dataclass
class SpecialtyStatisticsConfig(DatabaseConfig):
    """[specialty_statistics] 专业统计配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True


class SpecialtyStatisticsWorker(BaseWorker):
    """专业统计 Worker：重算 cfdi_specialty 六个统计字段。"""

    SECTION: ClassVar[str] = "specialty_statistics"

    def load_config(self) -> Any:
        """加载 specialty_statistics 节点配置。

        Returns:
            解析后的 ``SpecialtyStatisticsConfig`` 实例。
        """
        db_cfg = load_database_config(self.config, self.logger)
        name = self.config.get(self.section, "name", fallback="专业统计")
        log_filename = self.config.get(self.section, "log_filename", fallback="cfdi_specialty_statistics.log")
        enabled = self.config.getboolean(self.section, "enabled", fallback=True)
        if self.logger:
            self.logger.info("  任务名称: {}", name)
        return SpecialtyStatisticsConfig(
            **asdict(db_cfg),
            name=name,
            log_filename=log_filename,
            enabled=enabled,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """按步骤执行专业统计重算。

        Returns:
            含 total、inserted、skipped、error 的标准结果。
        """
        with self.step(1, "加载配置和初始化"):
            # 加载数据库路径等运行配置
            cfg = self.load_config_safe()

        with self.step(2, "读取专业目录"):
            # 读取专业目录用于判断是否可执行统计
            rows = self._load_specialties(cfg)
            total_count = len(rows)
            if total_count == 0:
                self.logger.warning("  cfdi_specialty 为空，请先初始化备案专业目录")
            else:
                self.logger.info("  专业目录读取完成，总数 = {}", total_count)

        if total_count == 0:
            return self.empty_result(ok=True)

        with self.step(3, "重算专业机构与研究者数量"):
            # 根据研究者明细表按 full_name 前缀重算专业统计字段
            updated_count = self._refresh_specialty_counts(cfg)
            self.logger.info("  专业统计字段更新完成: {}", updated_count)

        with self.step(4, "汇总结果", end_division=False):
            self.logger.info("  专业总数: {}", total_count)
            self.logger.info("  更新专业数: {}", updated_count)

        return self.make_result(total_count, updated_count, 0, 0)

    def _load_specialties(self, cfg: SpecialtyStatisticsConfig) -> list[CFDISpecialty]:
        """读取全量专业目录。

        Args:
            cfg: 含数据库路径的配置。

        Returns:
            专业记录列表。
        """
        try:
            # 打开 CFDI SQLite 会话读取专业目录
            with session_scope(cfg) as session:
                repo = CFDISpecialtyRepository(session)
                return repo.list_all_specialties()
        except Exception as exc:
            raise DatabaseError(
                "读取专业目录失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc

    def _refresh_specialty_counts(
        self,
        cfg: SpecialtyStatisticsConfig,
    ) -> int:
        """重算专业表六个统计字段。

        Args:
            cfg: 含数据库路径的配置。

        Returns:
            更新专业行数。
        """
        try:
            # 打开 CFDI SQLite 会话批量刷新专业统计字段
            with session_scope(cfg) as session:
                repo = CFDISpecialtyRepository(session)
                attached_rows = repo.list_all_specialties()
                updated_count = 0
                # 每个节点按自身 full_name 前缀匹配统计，父级不做子级累加
                for specialty in attached_rows:
                    full_name = (specialty.full_name or "").strip()
                    # 使用 cfdi_investigator.specialty_name 前缀匹配统计
                    counts = repo.calculate_counts_by_full_names([full_name] if full_name else [])
                    repo.update_specialty_counts(specialty, counts, commit=False)
                    updated_count += 1
                session.commit()
                return updated_count
        except Exception as exc:
            raise DatabaseError(
                "重算专业统计失败",
                context={"database_path": cfg.database_path},
                cause=exc,
            ) from exc


if __name__ == "__main__":
    SpecialtyStatisticsWorker.main()
