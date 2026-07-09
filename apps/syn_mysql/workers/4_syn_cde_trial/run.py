"""CDE 临床试验数据同步 Worker。

从 CDE Trial SQLite 同步到 Web MySQL，统计表同步前会清空目标表。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.syn_mysql.utils.table_sync import TableSyncSpec, execute_sync_task_pipeline
from common.base_worker import BaseWorker


@dataclass
class SynCDETrialConfig:
    """[syn_cde_trial] 与 [database] 合并后的配置。"""

    section: str = "syn_cde_trial"
    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 1

    cde_trial_database_path: str = ""

    web_db_host: str = "127.0.0.1"
    web_db_port: int = 33061
    web_db_user: str = "root"
    web_db_password: str = ""
    web_db_database: str = "trials-web-api"

    busy_timeout_ms: int = 60000
    use_wal_mode: bool = True


class SynCDETrialWorker(BaseWorker):
    """CDE 临床试验数据同步 Worker。"""

    SECTION: ClassVar[str] = "syn_cde_trial"
    SOURCE_DB_LABEL: ClassVar[str] = "cde_trial"

    _TABLE_SPECS: ClassVar[list[TableSyncSpec]] = [
        TableSyncSpec("cde_trial", "cde_trial", mode="upsert"),
        TableSyncSpec("cde_trial_change_log", "cde_trial_change_log", mode="upsert"),
        TableSyncSpec("cde_trial_institution", "cde_trial_institution", mode="upsert"),
        TableSyncSpec("cde_trial_institution_statistic", "cde_trial_institution_statistic", mode="upsert", clear_before_sync=True),
        TableSyncSpec("cde_trial_investigator", "cde_trial_investigator", mode="upsert"),
        TableSyncSpec("cde_trial_investigator_statistic", "cde_trial_investigator_statistic", mode="upsert", clear_before_sync=True),
        TableSyncSpec("cde_trial_sponsor", "cde_trial_sponsor", mode="upsert"),
        TableSyncSpec("cde_trial_sponsor_statistic", "cde_trial_sponsor_statistic", mode="upsert", clear_before_sync=True),
        TableSyncSpec("cde_trial_drug", "cde_trial_drug", mode="upsert"),
        TableSyncSpec("cde_trial_ethic", "cde_trial_ethic", mode="upsert"),
    ]

    def load_config(self) -> SynCDETrialConfig:
        """加载 syn_cde_trial 与 database 节点配置。"""
        sec = self.SECTION
        db_sec = "database"

        name = self.config.get(sec, "name", fallback="同步 CDE 临床试验数据").strip() or "同步 CDE 临床试验数据"
        log_filename = self.config.get(sec, "log_filename", fallback="").strip() or ""
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = max(1, self.config.getint(sec, "thread_count", fallback=1))
        cde_trial_database_path = self.config.get(db_sec, "cde_trial_database_path", fallback="").strip()

        web_db_host = self.config.get(db_sec, "web_db_host", fallback="127.0.0.1").strip() or "127.0.0.1"
        web_db_port = self.config.getint(db_sec, "web_db_port", fallback=33061)
        web_db_user = self.config.get(db_sec, "web_db_user", fallback="root").strip() or "root"
        web_db_password = self.config.get(db_sec, "web_db_password", fallback="").strip()
        web_db_database = self.config.get(db_sec, "web_db_database", fallback="trials-web-api").strip() or "trials-web-api"
        busy_timeout_ms = self.config.getint(db_sec, "busy_timeout_ms", fallback=60000)
        use_wal_mode = self.config.getboolean(db_sec, "use_wal_mode", fallback=True)

        if self.logger:  # 输出当前 Worker 的关键配置，便于核对数据源
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  {} 数据库: {}", self.SOURCE_DB_LABEL, cde_trial_database_path)
            self.logger.info("  同步目标: Web MySQL ({}:{}/{})", web_db_host, web_db_port, web_db_database)
            self.logger.info("  同步表数量: {}", len(self._TABLE_SPECS))

        return SynCDETrialConfig(
            section=sec,
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=thread_count,
            cde_trial_database_path=cde_trial_database_path,
            web_db_host=web_db_host,
            web_db_port=web_db_port,
            web_db_user=web_db_user,
            web_db_password=web_db_password,
            web_db_database=web_db_database,
            busy_timeout_ms=busy_timeout_ms,
            use_wal_mode=use_wal_mode,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """执行 CDE 临床试验数据同步步骤。"""
        with self.step(1, "加载配置和初始化"):
            cfg: SynCDETrialConfig = self.load_config_safe()  # 读取并校验当前 Worker 配置
            if not cfg.enabled:  # 任务禁用时直接返回空结果
                self.logger.info("  任务已禁用")
                return self.make_result(0, 0, 0, 0)
            source_db = Path(cfg.cde_trial_database_path)  # 解析源 SQLite 路径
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
    SynCDETrialWorker.main()
