"""CFDI 数据同步 Worker。

从 MySQL cfdi_* 表同步到 CFDI SQLite；机构/研究者/监督检查按业务键 upsert 并全字段覆盖更新。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.syn_sqlite.utils.table_sync import TableSyncSpec, execute_sync_task_pipeline
from common.base_worker import BaseWorker


@dataclass
class SynCFDIConfig:
    """[syn_cfdi] 与 [database] 合并后的配置。"""

    section: str = "syn_cfdi"
    name: str = ""
    log_filename: str = ""
    enabled: bool = True
    thread_count: int = 1

    cfdi_database_path: str = ""

    web_db_host: str = "127.0.0.1"
    web_db_port: int = 33061
    web_db_user: str = "root"
    web_db_password: str = ""
    web_db_database: str = "trials-web-api"

    busy_timeout_ms: int = 60000
    use_wal_mode: bool = True


class SynCFDIWorker(BaseWorker):
    """CFDI 数据同步 Worker。"""

    SECTION: ClassVar[str] = "syn_cfdi"
    TARGET_DB_LABEL: ClassVar[str] = "cfdi"

    _TABLE_SPECS: ClassVar[list[TableSyncSpec]] = [
        TableSyncSpec(
            source_table="cfdi_institution",
            target_table="cfdi_institution",
            mode="upsert",
            match_columns=("registration_number",),
            required_columns=("registration_number",),
        ),
        TableSyncSpec(
            source_table="cfdi_investigator",
            target_table="cfdi_investigator",
            mode="upsert",
            match_columns=("registration_number", "specialty_name", "principal_investigator"),
            required_columns=("registration_number", "specialty_name", "principal_investigator"),
        ),
        TableSyncSpec(
            source_table="cfdi_inspection",
            target_table="cfdi_inspection",
            mode="upsert",
            match_columns=("registration_number", "institution_name", "inspection_date", "inspection_category"),
            required_columns=("registration_number", "institution_name", "inspection_date", "inspection_category"),
        ),
        TableSyncSpec("cfdi_institution_change", "cfdi_institution_change"),
        TableSyncSpec(
            source_table="cfdi_institution_fetch_log",
            target_table="cfdi_institution_fetch_log",
            mode="insert_missing",
            match_columns=("uid",),
            required_columns=("uid",),
        ),
    ]

    def load_config(self) -> SynCFDIConfig:
        """加载 syn_cfdi 与 database 节点配置。"""
        sec = self.SECTION
        db_sec = "database"
        name = self.config.get(sec, "name", fallback="同步 CFDI 数据").strip() or "同步 CFDI 数据"
        log_filename = self.config.get(sec, "log_filename", fallback="").strip() or ""
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = max(1, self.config.getint(sec, "thread_count", fallback=1))
        cfdi_database_path = self.config.get(db_sec, "cfdi_database_path", fallback="").strip()
        web_db_host = self.config.get(db_sec, "web_db_host", fallback="127.0.0.1").strip() or "127.0.0.1"
        web_db_port = self.config.getint(db_sec, "web_db_port", fallback=33061)
        web_db_user = self.config.get(db_sec, "web_db_user", fallback="root").strip() or "root"
        web_db_password = self.config.get(db_sec, "web_db_password", fallback="").strip()
        web_db_database = self.config.get(db_sec, "web_db_database", fallback="trials-web-api").strip() or "trials-web-api"
        busy_timeout_ms = self.config.getint(db_sec, "busy_timeout_ms", fallback=60000)
        use_wal_mode = self.config.getboolean(db_sec, "use_wal_mode", fallback=True)

        if self.logger:  # 输出当前 Worker 的关键配置，便于核对同步目标
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  {} 数据库: {}", self.TARGET_DB_LABEL, cfdi_database_path)
            self.logger.info("  同步源: Web MySQL ({}:{}/{})", web_db_host, web_db_port, web_db_database)
            self.logger.info("  同步表数量: {}", len(self._TABLE_SPECS))

        return SynCFDIConfig(
            section=sec,
            name=name,
            log_filename=log_filename,
            enabled=enabled,
            thread_count=thread_count,
            cfdi_database_path=cfdi_database_path,
            web_db_host=web_db_host,
            web_db_port=web_db_port,
            web_db_user=web_db_user,
            web_db_password=web_db_password,
            web_db_database=web_db_database,
            busy_timeout_ms=busy_timeout_ms,
            use_wal_mode=use_wal_mode,
        )

    def _execute_steps(self) -> dict[str, Any]:
        """执行 CFDI 数据同步步骤。"""
        with self.step(1, "加载配置和初始化"):
            cfg: SynCFDIConfig = self.load_config_safe()  # 读取并校验当前 Worker 配置
            if not cfg.enabled:  # 任务禁用时直接返回空结果
                self.logger.info("  任务已禁用")
                return self.make_result(0, 0, 0, 0)
            target_db = Path(cfg.cfdi_database_path)  # 解析目标 SQLite 路径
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
    SynCFDIWorker.main()
