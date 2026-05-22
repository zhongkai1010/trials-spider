"""trials-spider 核心数据同步 Worker。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar, Dict, List, Tuple

from common.base_worker import BaseWorker
from utils.sync import count_pending_rows, sync_one_table

TABLE_NAME = Tuple[str, str, str]


@dataclass
class SynTrialsConfig:
    """[syn_trials] 与 [database] 合并后的配置。"""

    section: str = "syn_trials"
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


class SynTrialsWorker(BaseWorker):
    """trials-spider 核心数据同步 Worker。"""

    SECTION: ClassVar[str] = "syn_trials"

    _TABLES: ClassVar[List[TABLE_NAME]] = [
        ("步骤2", "trials_standard_institutions", "trials_standard_institution"),
        ("步骤3", "trials_institution_names", "trials_institution_name"),
        ("步骤4", "trials_institution_similarity", "trials_institution_similarity"),
        ("步骤5", "trials_standard_investigators", "trials_standard_investigator"),
        ("步骤6", "trials_investigator_names", "trials_investigator_name"),
    ]

    def load_config(self) -> Any:
        sec = self.SECTION
        db_sec = "database"

        def _g(key: str, fallback: str = "") -> str:
            return self.config.get(db_sec, key, fallback=fallback).strip()

        name = (
            self.config.get(sec, "name", fallback="同步 trials-spider 核心数据").strip()
            or "同步 trials-spider 核心数据"
        )
        log_filename = self.config.get(sec, "log_filename", fallback="").strip() or ""
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = max(1, self.config.getint(sec, "thread_count", fallback=1))

        trials_database_path = _g("trials_database_path", "")

        web_db_host = _g("web_db_host", "127.0.0.1") or "127.0.0.1"
        web_db_port = self.config.getint(db_sec, "web_db_port", fallback=33061)
        web_db_user = _g("web_db_user", "root") or "root"
        web_db_password = _g("web_db_password", "")
        web_db_database = _g("web_db_database", "trials-web-api") or "trials-web-api"

        busy_timeout_ms = self.config.getint(db_sec, "busy_timeout_ms", fallback=60000)
        use_wal_mode = self.config.getboolean(db_sec, "use_wal_mode", fallback=True)

        if self.logger:
            self.logger.info("  任务名称: %s", name)
            self.logger.info("  trials 数据库: %s", trials_database_path)
            self.logger.info("  同步目标: Web MySQL (%s:%d/%s)", web_db_host, web_db_port, web_db_database)

        return SynTrialsConfig(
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

    def execute(self) -> Dict[str, Any]:
        return self._execute_steps()

    def _execute_steps(self) -> Dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: SynTrialsConfig = self.load_config_safe()
            if not cfg.enabled:
                self.logger.info("  任务已禁用")
                return self.make_result(0, 0, 0, 0)
            source_db = Path(cfg.trials_database_path)
            if not source_db.is_file():
                self.logger.error("  trials 数据库不存在: %s", source_db)
                return self.make_result(0, 0, 0, 1)

        total_all = 0
        inserted_all = 0
        skipped_all = 0
        error_all = 0

        for step_label, source_table, target_table in self._TABLES:
            with self.step(0, step_label):
                pending = count_pending_rows(str(source_db), source_table, cfg, self.logger)
                self.logger.info("  表 %s is_sync=0 总数: %d", source_table, pending)
                total_all += pending
                if pending <= 0:
                    self.logger.info("  无需处理，跳过执行")
                    continue

                stats = sync_one_table(
                    cfg,
                    str(source_db),
                    source_table,
                    target_table,
                    self.logger,
                    f"{step_label} {source_table}",
                )
                inserted_all += int(stats.get("inserted", 0) or 0)
                skipped_all += int(stats.get("skipped", 0) or 0)
                error_all += int(stats.get("error", 0) or 0)

        with self.step(99, "结果统计", end_division=False):
            self.logger.info(
                "  总待处理: %d, 插入: %d, 跳过: %d, 失败: %d", total_all, inserted_all, skipped_all, error_all
            )

        return self.make_result(total_all, inserted_all, skipped_all, error_all)
