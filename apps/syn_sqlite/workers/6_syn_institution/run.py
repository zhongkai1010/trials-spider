"""机构数据同步 Worker。

从 Web MySQL 同步到 institution SQLite；三张表均先清空 SQLite 目标表，再全量写入 MySQL 源数据。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.syn_sqlite.utils.table_sync import TableSyncSpec, execute_sync_task_pipeline
from common.base_worker import BaseWorker


@dataclass
class SynInstitutionConfig:
    """[syn_institution] 与 [database] 合并后的配置。"""

    section: str = "syn_institution"
    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 1
    trials_institution_database_path: str = ""
    web_db_host: str = "127.0.0.1"
    web_db_port: int = 33061
    web_db_user: str = "root"
    web_db_password: str = ""
    web_db_database: str = "trials-web-api"
    busy_timeout_ms: int = 60000
    use_wal_mode: bool = True


class SynInstitutionWorker(BaseWorker):
    """机构数据同步 Worker。"""

    SECTION: ClassVar[str] = "syn_institution"
    TARGET_DB_LABEL: ClassVar[str] = "trials_institution"

    _TABLE_SPECS: ClassVar[list[TableSyncSpec]] = [
        TableSyncSpec("trials_institution", "trials_institution", clear_before_sync=True),
        TableSyncSpec("trials_institution_project", "trials_institution_project", clear_before_sync=True),
        TableSyncSpec("trials_institution_similarity", "trials_institution_similarity", clear_before_sync=True),
    ]

    def load_config(self) -> SynInstitutionConfig:
        """加载 syn_institution 与 database 节点配置。"""
        sec = self.SECTION
        db_sec = "database"
        name = self.config.get(sec, "name", fallback="同步机构数据").strip() or "同步机构数据"
        log_filename = self.config.get(sec, "log_filename", fallback="").strip() or ""
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = max(1, self.config.getint(sec, "thread_count", fallback=1))
        db_path = self.config.get(db_sec, "trials_institution_database_path", fallback="").strip()
        web_db_host = self.config.get(db_sec, "web_db_host", fallback="127.0.0.1").strip() or "127.0.0.1"
        web_db_port = self.config.getint(db_sec, "web_db_port", fallback=33061)
        web_db_user = self.config.get(db_sec, "web_db_user", fallback="root").strip() or "root"
        web_db_password = self.config.get(db_sec, "web_db_password", fallback="").strip()
        web_db_database = self.config.get(db_sec, "web_db_database", fallback="trials-web-api").strip() or "trials-web-api"
        busy_timeout_ms = self.config.getint(db_sec, "busy_timeout_ms", fallback=60000)
        use_wal_mode = self.config.getboolean(db_sec, "use_wal_mode", fallback=True)

        if self.logger:  # 输出当前 Worker 的关键配置，便于核对同步目标
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  {} 数据库: {}", self.TARGET_DB_LABEL, db_path)
            self.logger.info("  同步源: Web MySQL ({}:{}/{})", web_db_host, web_db_port, web_db_database)
            self.logger.info("  同步表数量: {}", len(self._TABLE_SPECS))

        return SynInstitutionConfig(
            sec, name, log_filename, enabled, thread_count, db_path, web_db_host, web_db_port, web_db_user, web_db_password, web_db_database, busy_timeout_ms, use_wal_mode
        )

    def _execute_steps(self) -> dict[str, Any]:
        """执行机构数据同步步骤。"""
        with self.step(1, "加载配置和初始化"):
            cfg: SynInstitutionConfig = self.load_config_safe()  # 读取并校验当前 Worker 配置
            if not cfg.enabled:  # 任务禁用时直接返回空结果
                self.logger.info("  任务已禁用")
                return self.make_result(0, 0, 0, 0)
            target_db = Path(cfg.trials_institution_database_path)  # 解析目标 SQLite 路径
            if not target_db.parent.exists():  # 目标目录不存在时先创建
                target_db.parent.mkdir(parents=True, exist_ok=True)

        stats = execute_sync_task_pipeline(self, cfg, target_db, self._TABLE_SPECS, self.logger)  # 按配置筛选并执行表任务
        return self.make_result(
            stats["processed"],
            stats["inserted"] + stats["updated"],
            stats["skipped"],
            stats["error"],
        )


if __name__ == "__main__":
    SynInstitutionWorker.main()
