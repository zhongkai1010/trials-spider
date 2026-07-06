"""CFDI 数据同步 Worker。

从 CFDI SQLite 同步到 Web MySQL，各表按业务键 upsert 或仅补缺失。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.syn_mysql.utils.table_sync import (
    TableSyncSpec,
    check_table_specs,
    count_source_rows,
    execute_table_sync,
    log_table_check,
)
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
    SOURCE_DB_LABEL: ClassVar[str] = "cfdi"
    _CFDI_INSTITUTION_TABLE: ClassVar[str] = "cfdi_institution"

    _TABLE_SPECS: ClassVar[list[TableSyncSpec]] = [
        TableSyncSpec(
            source_table="cfdi_institution",
            target_table="cfdi_institution",
            mode="upsert",
            match_columns=("registration_number",),
            update_columns=(
                "institution_name",
                "address",
                "province",
                "city",
                "district",
                "contact_person",
                "contact_info",
                "registration_status",
                "specialty_count",
                "investigator_count",
                "is_deleted",
            ),
            required_columns=("registration_number",),
        ),
        TableSyncSpec(
            source_table="cfdi_investigator",
            target_table="cfdi_investigator",
            mode="upsert",
            match_columns=("registration_number", "specialty_name", "principal_investigator"),
            update_columns=("is_cancelled",),
            required_columns=("registration_number", "specialty_name", "principal_investigator"),
        ),
        TableSyncSpec(
            source_table="cfdi_inspection",
            target_table="cfdi_inspection",
            mode="insert_missing",
            match_columns=("registration_number", "institution_name", "inspection_date", "inspection_category"),
            required_columns=("registration_number", "institution_name", "inspection_date", "inspection_category"),
        ),
        TableSyncSpec(
            source_table="cfdi_institution_change",
            target_table="cfdi_institution_change",
            mode="insert_missing",
            match_columns=("registration_number", "source_time", "compare_time"),
            required_columns=("registration_number", "source_time", "compare_time"),
        ),
        TableSyncSpec(
            source_table="cfdi_specialty",
            target_table="cfdi_specialty",
            mode="upsert",
            match_columns=("specialty_name", "full_name"),
            required_columns=("specialty_name", "full_name"),
        ),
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

        if self.logger:  # 输出当前 Worker 的关键配置，便于核对数据源
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  {} 数据库: {}", self.SOURCE_DB_LABEL, cfdi_database_path)
            self.logger.info("  同步目标: Web MySQL ({}:{}/{})", web_db_host, web_db_port, web_db_database)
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
            source_db = Path(cfg.cfdi_database_path)  # 解析源 SQLite 路径
            if not source_db.is_file():  # 源数据库文件不存在则终止当前 Worker
                self.logger.error("  {} 数据库不存在: {}", self.SOURCE_DB_LABEL, source_db)
                return self.make_result(0, 0, 0, 1)

        with self.step(2, "检查目标表是否存在"):
            check_results = check_table_specs(cfg, source_db, self._TABLE_SPECS)  # 逐表检查源/目标表是否存在
            for item in check_results:  # 输出每张表的检查结果
                log_table_check(item, self.logger)

        total_all = 0
        inserted_all = 0
        updated_all = 0
        skipped_all = 0
        error_all = 0

        for step_idx, item in enumerate(check_results, start=3):  # 每张表单独作为一个同步步骤
            with self.step(step_idx, f"同步 {item.source_table} -> {item.target_table}"):
                if not item.target_exists:  # 目标表不存在时跳过当前表
                    self.logger.warning("  目标表不存在，跳过同步")
                    continue
                if not item.source_exists:  # 源表不存在时跳过当前表
                    self.logger.warning("  源表不存在，跳过同步")
                    continue

                pending = count_source_rows(source_db, item.source_table, cfg, self.logger)  # 统计当前源表待处理数量
                self.logger.info("  表 {} 源行总数: {}", item.source_table, pending)
                total_all += pending
                if pending <= 0:  # 空表无需继续执行同步
                    self.logger.info("  无需处理，跳过执行")
                    continue

                spec = self._get_table_spec(item.source_table)  # 获取当前表的同步策略
                stats = execute_table_sync(cfg, source_db, spec, self.logger, f"{item.source_table} -> {item.target_table}")  # 执行当前表同步
                inserted_all += stats.get("inserted", 0) or 0
                updated_all += stats.get("updated", 0) or 0
                skipped_all += stats.get("skipped", 0) or 0
                error_all += stats.get("error", 0) or 0
                self.logger.info(
                    "  源表总数: {}, 新增: {}, 更新: {}, 跳过: {}",
                    pending,
                    stats.get("inserted", 0) or 0,
                    stats.get("updated", 0) or 0,
                    stats.get("skipped", 0) or 0,
                )

                if item.source_table == self._CFDI_INSTITUTION_TABLE:  # 机构表额外强调更新数量
                    self.logger.info("  机构表更新数: {}", stats.get("updated", 0) or 0)

        summary_step = len(self._TABLE_SPECS) + 3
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

    @staticmethod
    def _get_table_spec(source_table: str) -> TableSyncSpec:
        """按源表名获取同步策略。"""
        for spec in SynCFDIWorker._TABLE_SPECS:  # 按源表名定位当前同步策略
            if spec.source_table == source_table:
                return spec
        raise ValueError(f"未找到同步策略: {source_table}")


if __name__ == "__main__":
    SynCFDIWorker.main()
