"""CDE 药品审评数据同步 Worker。

从 MySQL cde_* 表同步到 CDE SQLite，按 uid 去重。
同步表与 ``database/models/cde.py`` 中 ORM 定义一致。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.syn_sqlite.utils.sync_worker import TABLE_MAPPING, run_mysql_sqlite_table_sync
from common.base_worker import BaseWorker

# 与 database/models/cde.py 中 __tablename__ 一致，源表与目标表同名
_CDE_TABLE_NAMES: tuple[str, ...] = (
    "cde_accept",
    "cde_accept_review",
    "cde_review_new",
    "cde_review_supplement",
    "cde_review_direct",
    "cde_communication",
    "cde_priority",
    "cde_breakthrough",
    "cde_problem",
    "cde_default",
    "cde_market_drug",
    "cde_conditional",
    "cde_material_api",
    "cde_material_certificate",
    "cde_material_package",
    "cde_chemical_drug",
    "cde_timeline_accept",
    "cde_timeline_company",
)


@dataclass
class SynCDEConfig:
    """[syn_cde] 与 [database] 合并后的配置。"""

    section: str = "syn_cde"
    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 1

    cde_database_path: str = ""

    web_db_host: str = "127.0.0.1"
    web_db_port: int = 33061
    web_db_user: str = "root"
    web_db_password: str = ""
    web_db_database: str = "trials-web-api"

    busy_timeout_ms: int = 60000
    use_wal_mode: bool = True


class SynCDEWorker(BaseWorker):
    """CDE 药品审评数据同步 Worker。"""

    SECTION: ClassVar[str] = "syn_cde"

    _TABLES: ClassVar[list[TABLE_MAPPING]] = [(name, name) for name in _CDE_TABLE_NAMES]

    def load_config(self) -> Any:
        sec = self.SECTION
        db_sec = "database"

        def _g(key: str, fallback: str = "") -> str:
            return self.config.get(db_sec, key, fallback=fallback).strip()

        name = self.config.get(sec, "name", fallback="同步 CDE 数据").strip() or "同步 CDE 数据"
        log_filename = self.config.get(sec, "log_filename", fallback="").strip() or ""
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = max(1, self.config.getint(sec, "thread_count", fallback=1))

        cde_database_path = _g("cde_database_path", "")

        web_db_host = _g("web_db_host", "127.0.0.1") or "127.0.0.1"
        web_db_port = self.config.getint(db_sec, "web_db_port", fallback=33061)
        web_db_user = _g("web_db_user", "root") or "root"
        web_db_password = _g("web_db_password", "")
        web_db_database = _g("web_db_database", "trials-web-api") or "trials-web-api"

        busy_timeout_ms = self.config.getint(db_sec, "busy_timeout_ms", fallback=60000)
        use_wal_mode = self.config.getboolean(db_sec, "use_wal_mode", fallback=True)

        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  cde 数据库: {}", cde_database_path)
            self.logger.info("  同步源: Web MySQL ({}:{}/{})", web_db_host, web_db_port, web_db_database)
            self.logger.info("  同步表数量: {}", len(self._TABLES))

        return SynCDEConfig(
            section=sec,
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=thread_count,
            cde_database_path=cde_database_path,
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
            cfg: SynCDEConfig = self.load_config_safe()
            if not cfg.enabled:
                self.logger.info("  任务已禁用")
                return self.make_result(0, 0, 0, 0)
            target_db = Path(cfg.cde_database_path)
            if not target_db.parent.exists():
                target_db.parent.mkdir(parents=True, exist_ok=True)

        return run_mysql_sqlite_table_sync(self, cfg, target_db, self._TABLES)


if __name__ == "__main__":
    SynCDEWorker.main()
