"""机构数据同步 Worker。

从 trials-spider SQLite 迁移到 Web MySQL，按 uid 去重同步（已存在则跳过）。
同步表与 ``database/models/institution.py`` 中 ORM 定义一致。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.syn_mysql.utils.sync_worker import TABLE_MAPPING, run_sqlite_mysql_table_sync
from apps.syn_mysql.utils.types import build_same_name_mappings
from common.base_worker import BaseWorker

_INSTITUTION_TABLE_NAMES: tuple[str, ...] = (
    "trials_institution",
    "trials_institution_project",
    "trials_institution_similarity",
)


@dataclass
class SynInstitutionConfig:
    """[syn_institution] 与 [database] 合并后的配置。"""

    section: str = "syn_institution"
    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 1

    trials_database_path: str = ""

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

    _TABLES: ClassVar[list[TABLE_MAPPING]] = build_same_name_mappings(_INSTITUTION_TABLE_NAMES)

    def load_config(self) -> Any:
        sec = self.SECTION
        db_sec = "database"

        def _g(key: str, fallback: str = "") -> str:
            return self.config.get(db_sec, key, fallback=fallback).strip()

        name = self.config.get(sec, "name", fallback="同步机构数据").strip() or "同步机构数据"
        log_filename = self.config.get(sec, "log_filename", fallback="").strip() or ""
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = max(1, self.config.getint(sec, "thread_count", fallback=1))

        trials_database_path = _g("trials_institution_database_path", "")

        web_db_host = _g("web_db_host", "127.0.0.1") or "127.0.0.1"
        web_db_port = self.config.getint(db_sec, "web_db_port", fallback=33061)
        web_db_user = _g("web_db_user", "root") or "root"
        web_db_password = _g("web_db_password", "")
        web_db_database = _g("web_db_database", "trials-web-api") or "trials-web-api"

        busy_timeout_ms = self.config.getint(db_sec, "busy_timeout_ms", fallback=60000)
        use_wal_mode = self.config.getboolean(db_sec, "use_wal_mode", fallback=True)

        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  trials 数据库: {}", trials_database_path)
            self.logger.info("  同步目标: Web MySQL ({}:{}/{})", web_db_host, web_db_port, web_db_database)
            self.logger.info("  同步表数量: {}", len(self._TABLES))

        return SynInstitutionConfig(
            section=sec,
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=thread_count,
            trials_database_path=trials_database_path,
            web_db_host=web_db_host,
            web_db_port=web_db_port,
            web_db_user=web_db_user,
            web_db_password=web_db_password,
            web_db_database=web_db_database,
            busy_timeout_ms=busy_timeout_ms,
            use_wal_mode=use_wal_mode,
        )

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: SynInstitutionConfig = self.load_config_safe()
            if not cfg.enabled:
                self.logger.info("  任务已禁用")
                return self.make_result(0, 0, 0, 0)
            source_db = Path(cfg.trials_database_path)
            if not source_db.is_file():
                self.logger.error("  trials 数据库不存在: {}", source_db)
                return self.make_result(0, 0, 0, 1)

        skip_if_columns_by_table = {
            "trials_institution": ["name"],
        }

        return run_sqlite_mysql_table_sync(
            self,
            cfg,
            source_db,
            self._TABLES,
            skip_if_columns_by_table=skip_if_columns_by_table,
            clear_target_tables={"trials_institution_similarity"},
        )


if __name__ == "__main__":
    SynInstitutionWorker.main()
