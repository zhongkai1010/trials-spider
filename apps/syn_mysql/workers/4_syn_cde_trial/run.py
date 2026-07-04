"""CDE 临床试验数据同步 Worker。

从 spider-cde-trial SQLite 迁移到 Web MySQL，按 uid upsert（已存在则更新）。
同步表与 ``database/models/cde_trial*.py`` 中 ORM 定义一致；
统计表在 Spider 侧为全量重算，同步前会先清空 MySQL 目标表再写入。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.syn_mysql.utils.mysql import (
    connect_web_mysql,
    table_exists as mysql_table_exists,
    truncate_table,
)
from apps.syn_mysql.utils.sqlite import open_sqlite, table_exists as sqlite_table_exists
from apps.syn_mysql.utils.sync import count_source_rows, sync_one_table_upsert
from apps.syn_mysql.utils.types import TABLE_MAPPING, build_same_name_mappings
from common.base_worker import BaseWorker

_CDE_TRIAL_TABLE_NAMES: tuple[str, ...] = (
    "cde_trial",
    "cde_trial_change_log",
    "cde_trial_institution",
    "cde_trial_institution_statistic",
    "cde_trial_investigator",
    "cde_trial_investigator_statistic",
    "cde_trial_sponsor",
    "cde_trial_sponsor_statistic",
    "cde_trial_drug",
    "cde_trial_ethic",
)

# Spider 统计 Worker 全量重算后会生成新 uid，MySQL 侧需先清空再同步
_FULL_REPLACE_SOURCE_TABLES: frozenset[str] = frozenset(
    {
        "cde_trial_sponsor_statistic",
        "cde_trial_institution_statistic",
        "cde_trial_investigator_statistic",
    }
)


@dataclass
class _TableCheckResult:
    """单张表的源/目标存在性检查结果."""

    source_table: str
    target_table: str
    source_exists: bool
    target_exists: bool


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
    """CDE 临床试验数据同步 Worker（按 uid upsert）。"""

    SECTION: ClassVar[str] = "syn_cde_trial"

    _TABLES: ClassVar[list[TABLE_MAPPING]] = build_same_name_mappings(_CDE_TRIAL_TABLE_NAMES)

    def load_config(self) -> Any:
        sec = self.SECTION
        db_sec = "database"

        def _g(key: str, fallback: str = "") -> str:
            return self.config.get(db_sec, key, fallback=fallback).strip()

        name = self.config.get(sec, "name", fallback="同步 CDE 临床试验数据").strip() or "同步 CDE 临床试验数据"
        log_filename = self.config.get(sec, "log_filename", fallback="").strip() or ""
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = max(1, self.config.getint(sec, "thread_count", fallback=1))

        cde_trial_database_path = _g("cde_trial_database_path", "")

        web_db_host = _g("web_db_host", "127.0.0.1") or "127.0.0.1"
        web_db_port = self.config.getint(db_sec, "web_db_port", fallback=33061)
        web_db_user = _g("web_db_user", "root") or "root"
        web_db_password = _g("web_db_password", "")
        web_db_database = _g("web_db_database", "trials-web-api") or "trials-web-api"

        busy_timeout_ms = self.config.getint(db_sec, "busy_timeout_ms", fallback=60000)
        use_wal_mode = self.config.getboolean(db_sec, "use_wal_mode", fallback=True)

        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  cde_trial 数据库: {}", cde_trial_database_path)
            self.logger.info("  同步目标: Web MySQL ({}:{}/{})", web_db_host, web_db_port, web_db_database)
            self.logger.info("  同步表数量: {}", len(self._TABLES))
            self.logger.info("  同步策略: 按 uid upsert（已存在则更新）")
            if _FULL_REPLACE_SOURCE_TABLES:
                self.logger.info(
                    "  全量重算表: {}（同步前清空 MySQL 目标表）",
                    ", ".join(sorted(_FULL_REPLACE_SOURCE_TABLES)),
                )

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

    @staticmethod
    def _check_table_mappings(
        cfg: SynCDETrialConfig,
        source_db: Path,
        tables: list[TABLE_MAPPING],
    ) -> list[_TableCheckResult]:
        """检查各映射的源表与目标表是否存在."""
        src_conn = open_sqlite(source_db, cfg.busy_timeout_ms, cfg.use_wal_mode)
        mysql_conn = connect_web_mysql(cfg)
        try:
            results: list[_TableCheckResult] = []
            for source_table, target_table in tables:
                results.append(
                    _TableCheckResult(
                        source_table=source_table,
                        target_table=target_table,
                        source_exists=sqlite_table_exists(src_conn, source_table),
                        target_exists=mysql_table_exists(mysql_conn, target_table),
                    )
                )
            return results
        finally:
            mysql_conn.close()
            src_conn.close()

    @staticmethod
    def _log_table_check(item: _TableCheckResult, logger: Any) -> None:
        """输出单张表的源/目标对比日志."""
        if not item.source_exists:
            logger.info("  源表：不存在，目标：{}", item.target_table if item.target_exists else "不存在")
            return
        if item.target_exists:
            logger.info("  源表：{}，目标：{}", item.source_table, item.target_table)
        else:
            logger.info("  源表：{}，目标：不存在", item.source_table)

    @staticmethod
    def _truncate_target_table(cfg: SynCDETrialConfig, target_table: str, logger: Any) -> None:
        """同步前清空 MySQL 目标表（用于 Spider 全量重算的统计表）。"""
        mysql_conn = connect_web_mysql(cfg)
        try:
            deleted = truncate_table(mysql_conn, target_table)
            logger.info("  已清空目标表 {}: {} 条", target_table, deleted)
        finally:
            mysql_conn.close()

    def _execute_steps(self) -> dict[str, Any]:
        with self.step(1, "加载配置和初始化"):
            cfg: SynCDETrialConfig = self.load_config_safe()
            if not cfg.enabled:
                self.logger.info("  任务已禁用")
                return self.make_result(0, 0, 0, 0)
            source_db = Path(cfg.cde_trial_database_path)
            if not source_db.is_file():
                self.logger.error("  cde_trial 数据库不存在: {}", source_db)
                return self.make_result(0, 0, 0, 1)

        with self.step(2, "检查目标表是否存在"):
            check_results = self._check_table_mappings(cfg, source_db, self._TABLES)
            for item in check_results:
                self._log_table_check(item, self.logger)

        total_all = 0
        inserted_all = 0
        updated_all = 0
        skipped_all = 0
        error_all = 0

        for step_idx, item in enumerate(check_results, start=3):
            step_desc = f"同步 {item.source_table} -> {item.target_table}"
            with self.step(step_idx, step_desc):
                if not item.target_exists:
                    self.logger.warning("  目标表不存在，跳过同步")
                    continue
                if not item.source_exists:
                    self.logger.warning("  源表不存在，跳过同步")
                    continue

                if item.source_table in _FULL_REPLACE_SOURCE_TABLES:
                    self._truncate_target_table(cfg, item.target_table, self.logger)

                pending = count_source_rows(str(source_db), item.source_table, cfg, self.logger)
                self.logger.info("  表 {} 源行总数: {}", item.source_table, pending)
                total_all += pending
                if pending <= 0:
                    self.logger.info("  无需处理，跳过执行")
                    continue

                stats = sync_one_table_upsert(
                    cfg,
                    str(source_db),
                    item.source_table,
                    item.target_table,
                    self.logger,
                    f"{item.source_table} -> {item.target_table}",
                )
                inserted = stats.get("inserted", 0) or 0
                updated = stats.get("updated", 0) or 0
                skipped = stats.get("skipped", 0) or 0
                inserted_all += inserted
                updated_all += updated
                skipped_all += skipped
                error_all += stats.get("error", 0) or 0

                self.logger.info(
                    "  源表总数: {}, 新增: {}, 更新: {}, 跳过: {}",
                    pending,
                    inserted,
                    updated,
                    skipped,
                )

        summary_step = len(self._TABLES) + 3
        with self.step(summary_step, "汇总结果", end_division=False):
            self.logger.info(
                "  总待处理: {}, 新增: {}, 更新: {}, 跳过: {}, 失败: {}",
                total_all,
                inserted_all,
                updated_all,
                skipped_all,
                error_all,
            )

        return self.make_result(total_all, inserted_all + updated_all, skipped_all, error_all)


if __name__ == "__main__":
    SynCDETrialWorker.main()
