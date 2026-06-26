"""区域数据同步 Worker。

从 region SQLite 迁移到 Web MySQL，按 uid 去重同步（已存在则跳过）。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.syn_mysql.utils.config import load_web_mysql_config
from apps.syn_mysql.utils.sync_worker import TABLE_MAPPING, run_sqlite_mysql_table_sync
from apps.syn_mysql.utils.types import SynMySQLConfig, build_same_name_mappings
from common.base_worker import BaseWorker

_REGION_TABLE_NAMES: tuple[str, ...] = (
    "region_country_code",
    "region_dmfw_mca",
    "region_standard_flat",
    "region_xzqh_mca",
)


@dataclass
class SynRegionConfig(SynMySQLConfig):
    """[syn_region] 与 [database] 合并后的配置。"""

    name: str = ""
    log_filename: str = ""
    enabled: bool = True

    region_database_path: str = ""


class SynRegionWorker(BaseWorker):
    """区域数据同步 Worker。"""

    SECTION: ClassVar[str] = "syn_region"

    _TABLES: ClassVar[list[TABLE_MAPPING]] = build_same_name_mappings(_REGION_TABLE_NAMES)

    def load_config(self) -> Any:
        sec = self.SECTION

        name = self.config.get(sec, "name", fallback="同步区域数据").strip() or "同步区域数据"
        log_filename = self.config.get(sec, "log_filename", fallback="").strip() or ""
        enabled = self.config.getboolean(sec, "enabled", fallback=True)

        region_database_path = self.config.get("database", "region_database_path", fallback="").strip()

        mysql_config = load_web_mysql_config(self.config, sec)

        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  region 数据库: {}", region_database_path)
            self.logger.info("  同步目标: Web MySQL ({}:{}/{})", mysql_config["web_db_host"], mysql_config["web_db_port"], mysql_config["web_db_database"])

        return SynRegionConfig(
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            region_database_path=region_database_path,
            **mysql_config,
        )

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: SynRegionConfig = self.load_config_safe()
            if not cfg.enabled:  # 任务已禁用则跳过
                self.logger.info("  任务已禁用")
                return self.make_result(0, 0, 0, 0)
            source_db = Path(cfg.region_database_path)
            if not source_db.is_file():  # 源数据库文件不存在则报错
                self.logger.error("  region 数据库不存在: {}", source_db)
                return self.make_result(0, 0, 0, 1)

        # 执行多表同步
        return run_sqlite_mysql_table_sync(self, cfg, source_db, self._TABLES)


if __name__ == "__main__":
    SynRegionWorker.main()
