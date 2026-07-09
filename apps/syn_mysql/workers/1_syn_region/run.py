"""区域数据同步 Worker。

从 region SQLite 同步到 Web MySQL，默认按 uid 判断目标表是否已存在。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.syn_mysql.utils.table_sync import TableSyncSpec, execute_sync_task_pipeline, same_name_specs
from common.base_worker import BaseWorker


@dataclass
class SynRegionConfig:
    """[syn_region] 与 [database] 合并后的配置。"""

    section: str = "syn_region"
    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 1

    region_database_path: str = ""

    web_db_host: str = "127.0.0.1"
    web_db_port: int = 33061
    web_db_user: str = "root"
    web_db_password: str = ""
    web_db_database: str = "trials-web-api"

    busy_timeout_ms: int = 60000
    use_wal_mode: bool = True


class SynRegionWorker(BaseWorker):
    """区域数据同步 Worker。"""

    SECTION: ClassVar[str] = "syn_region"
    SOURCE_DB_FIELD: ClassVar[str] = "region_database_path"
    SOURCE_DB_CONFIG_KEY: ClassVar[str] = "region_database_path"
    SOURCE_DB_LABEL: ClassVar[str] = "region"

    _TABLE_SPECS: ClassVar[list[TableSyncSpec]] = same_name_specs(
        (
            "region_country_code",
            "region_dmfw_mca",
            "region_standard_flat",
            "region_xzqh_mca",
        )
    )

    def load_config(self) -> SynRegionConfig:
        """加载 syn_region 与 database 节点配置。

        Returns:
            解析后的 ``SynRegionConfig`` 实例。
        """
        sec = self.SECTION
        db_sec = "database"

        name = self.config.get(sec, "name", fallback="同步区域数据").strip() or "同步区域数据"
        log_filename = self.config.get(sec, "log_filename", fallback="").strip() or ""
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = max(1, self.config.getint(sec, "thread_count", fallback=1))
        region_database_path = self.config.get(db_sec, self.SOURCE_DB_CONFIG_KEY, fallback="").strip()

        web_db_host = self.config.get(db_sec, "web_db_host", fallback="127.0.0.1").strip() or "127.0.0.1"
        web_db_port = self.config.getint(db_sec, "web_db_port", fallback=33061)
        web_db_user = self.config.get(db_sec, "web_db_user", fallback="root").strip() or "root"
        web_db_password = self.config.get(db_sec, "web_db_password", fallback="").strip()
        web_db_database = self.config.get(db_sec, "web_db_database", fallback="trials-web-api").strip() or "trials-web-api"
        busy_timeout_ms = self.config.getint(db_sec, "busy_timeout_ms", fallback=60000)
        use_wal_mode = self.config.getboolean(db_sec, "use_wal_mode", fallback=True)

        if self.logger:  # 输出当前 Worker 的关键配置，便于核对数据源
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  {} 数据库: {}", self.SOURCE_DB_LABEL, region_database_path)
            self.logger.info("  同步目标: Web MySQL ({}:{}/{})", web_db_host, web_db_port, web_db_database)
            self.logger.info("  同步表数量: {}", len(self._TABLE_SPECS))

        return SynRegionConfig(
            section=sec,
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=thread_count,
            region_database_path=region_database_path,
            web_db_host=web_db_host,
            web_db_port=web_db_port,
            web_db_user=web_db_user,
            web_db_password=web_db_password,
            web_db_database=web_db_database,
            busy_timeout_ms=busy_timeout_ms,
            use_wal_mode=use_wal_mode,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """执行区域数据同步步骤。"""
        with self.step(1, "加载配置和初始化"):
            cfg: SynRegionConfig = self.load_config_safe()  # 读取并校验当前 Worker 配置
            if not cfg.enabled:  # 任务禁用时直接返回空结果
                self.logger.info("  任务已禁用")
                return self.make_result(0, 0, 0, 0)
            source_db = Path(cfg.region_database_path)  # 解析源 SQLite 路径
            if not source_db.is_file():  # 源数据库文件不存在则终止当前 Worker
                self.logger.error("  {} 数据库不存在: {}", self.SOURCE_DB_LABEL, source_db)
                return self.make_result(0, 0, 0, 1)

        stats = execute_sync_task_pipeline(self, cfg, source_db, self._TABLE_SPECS, self.logger)  # 按配置筛选并执行表任务
        return self.make_result(
            stats["processed"],
            stats["inserted"] + stats["updated"],
            stats["skipped"],
            stats["error"],
        )


if __name__ == "__main__":
    SynRegionWorker.main()
