"""CFDI 数据同步 Worker。

步骤1: 加载配置和初始化
步骤2: 检查目标表是否存在
步骤3~N: 逐表同步（cfdi_institution 按 registration_number upsert，其余表按 uid 跳过）
步骤N+1: 汇总结果
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

from apps.syn_mysql.utils.mysql import (
    _safe_identifier,
    connect_web_mysql,
    insert_rows_ignore,
    load_columns as load_mysql_columns,
    table_exists as mysql_table_exists,
    update_rows_by_column,
)
from apps.syn_mysql.utils.sqlite import (
    count_table_rows,
    fetch_rows,
    load_columns as load_sqlite_columns,
    open_sqlite,
    table_exists as sqlite_table_exists,
)
from apps.syn_mysql.utils.sync import count_source_rows, sync_one_table
from apps.syn_mysql.utils.types import TABLE_MAPPING, TableCheckResult
from common.base_worker import BaseWorker
from common.log import Logger
from common.mysql import build_common_columns_ordered
from common.tqdm import create_tqdm

_INSTITUTION_SYNC_CHUNK_SIZE = 1000
_INSTITUTION_MATCH_COLUMN = "registration_number"
_INSTITUTION_UPDATE_COLUMNS: tuple[str, ...] = (
    "institution_name",
    "companyId",
    "contact_person",
    "contact_info",
    "registration_status",
    "address",
    "province",
    "city",
    "district",
    "is_deleted",
)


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

    _CFDI_INSTITUTION_TABLE = "cfdi_institution"

    _TABLES: ClassVar[list[TABLE_MAPPING]] = [
        ("cfdi_institution", "cfdi_institution"),
        ("cfdi_investigator", "cfdi_investigator"),
        ("cfdi_inspection", "cfdi_inspection"),
        ("cfdi_institution_change", "cfdi_institution_change"),
    ]

    def load_config(self) -> SynCFDIConfig:
        """加载 syn_cfdi 与 database 节点配置。

        Returns:
            解析后的 ``SynCFDIConfig`` 实例。
        """
        sec = self.SECTION
        db_sec = "database"

        def _g(key: str, fallback: str = "") -> str:
            return self.config.get(db_sec, key, fallback=fallback).strip()

        name = self.config.get(sec, "name", fallback="同步 CFDI 数据").strip() or "同步 CFDI 数据"
        log_filename = self.config.get(sec, "log_filename", fallback="").strip() or ""
        enabled = self.config.getboolean(sec, "enabled", fallback=True)
        thread_count = max(1, self.config.getint(sec, "thread_count", fallback=1))

        cfdi_database_path = _g("cfdi_database_path", "")

        web_db_host = _g("web_db_host", "127.0.0.1") or "127.0.0.1"
        web_db_port = self.config.getint(db_sec, "web_db_port", fallback=33061)
        web_db_user = _g("web_db_user", "root") or "root"
        web_db_password = _g("web_db_password", "")
        web_db_database = _g("web_db_database", "trials-web-api") or "trials-web-api"

        busy_timeout_ms = self.config.getint(db_sec, "busy_timeout_ms", fallback=60000)
        use_wal_mode = self.config.getboolean(db_sec, "use_wal_mode", fallback=True)

        if self.logger:
            self.logger.info("  任务名称: {}", name)
            self.logger.info("  cfdi 数据库: {}", cfdi_database_path)
            self.logger.info("  同步目标: Web MySQL ({}:{}/{})", web_db_host, web_db_port, web_db_database)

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
        """按步骤执行：加载配置 → 检查表 → 逐表同步 → 汇总。

        Returns:
            含 total、inserted、skipped、error 的统计字典。
        """
        # region 步骤1: 加载配置和初始化
        with self.step(1, "加载配置和初始化"):
            cfg = self.load_config_safe()  # 读取并校验 syn_cfdi 配置
            if not cfg.enabled:  # 任务已禁用则跳过
                self.logger.info("  任务已禁用")
                return self.make_result(0, 0, 0, 0)
            source_db = Path(cfg.cfdi_database_path)  # 解析源 SQLite 路径
            if not source_db.is_file():  # 源数据库文件不存在则报错
                self.logger.error("  cfdi 数据库不存在: {}", source_db)
                return self.make_result(0, 0, 0, 1)
        # endregion

        # region 步骤2: 检查目标表是否存在
        with self.step(2, "检查目标表是否存在"):
            check_results = self._check_table_mappings(cfg, source_db, self._TABLES)  # 逐表检查源/目标是否存在
            for item in check_results:  # 输出每张表的源/目标状态
                self._log_table_check(item, self.logger)
        # endregion

        total_all = 0
        inserted_all = 0
        updated_all = 0
        skipped_all = 0
        error_all = 0

        # region 步骤3~N: 逐表同步
        for step_idx, item in enumerate(check_results, start=3):  # 每张映射表独立一步
            step_desc = f"同步 {item.source_table} -> {item.target_table}"
            with self.step(step_idx, step_desc):
                if not item.target_exists:  # MySQL 无目标表
                    self.logger.warning("  目标表不存在，跳过同步")
                    continue
                if not item.source_exists:  # SQLite 无源表
                    self.logger.warning("  源表不存在，跳过同步")
                    continue

                pending = count_source_rows(str(source_db), item.source_table, cfg, self.logger)  # 统计源表待同步行数
                self.logger.info("  表 {} 源行总数: {}", item.source_table, pending)
                total_all += pending  # 累加全库待处理总量
                if pending <= 0:  # 源表空表无需同步
                    self.logger.info("  无需处理，跳过执行")
                    continue

                stats = self._sync_one_mapped_table(cfg, source_db, item, self.logger)  # 按表策略执行 SQLite→MySQL 同步
                inserted_all += stats.get("inserted", 0) or 0  # 累加插入数
                updated_all += stats.get("updated", 0) or 0  # 累加更新数
                skipped_all += stats.get("skipped", 0) or 0  # 累加跳过数
                error_all += stats.get("error", 0) or 0  # 累加失败数

                if item.source_table == self._CFDI_INSTITUTION_TABLE:  # 机构表额外输出更新数
                    self.logger.info(
                        "  插入: {}，更新: {}，跳过: {}，失败: {}",
                        stats.get("inserted", 0) or 0,
                        stats.get("updated", 0) or 0,
                        stats.get("skipped", 0) or 0,
                        stats.get("error", 0) or 0,
                    )
        # endregion

        # region 汇总结果
        summary_step = len(self._TABLES) + 3
        with self.step(summary_step, "汇总结果", end_division=False):
            self.logger.info(
                "  总待处理: {}, 插入: {}, 更新: {}, 跳过: {}, 失败: {}",
                total_all,
                inserted_all,
                updated_all,
                skipped_all,
                error_all,
            )
        # endregion

        return self.make_result(total_all, inserted_all, skipped_all, error_all)  # 汇总全流程统计

    @staticmethod
    def _empty_institution_sync_result() -> dict[str, int]:
        """构造空的机构表同步统计。"""
        return {"processed": 0, "inserted": 0, "updated": 0, "skipped": 0, "error": 0}

    @staticmethod
    def _extract_registration_number(row: dict[str, Any]) -> str:
        """从行数据提取备案号。"""
        return str(row.get(_INSTITUTION_MATCH_COLUMN) or "").strip()

    @staticmethod
    def _insert_institution_rows_with_fallback(
        mysql_conn: Any,
        target_table: str,
        col_list: str,
        common_cols: list[str],
        rows: list[dict[str, Any]],
        logger: Logger,
    ) -> tuple[int, int]:
        """机构表批量插入；整批失败时逐条回退。"""
        if not rows:  # 本批无新增行
            return 0, 0

        try:
            mysql_conn.begin()
            cur = mysql_conn.cursor()
            try:
                inserted = insert_rows_ignore(cur, target_table, col_list, common_cols, rows)  # 批量 INSERT IGNORE 去重
            finally:
                cur.close()
            mysql_conn.commit()
            return inserted, 0
        except Exception as exc:
            mysql_conn.rollback()
            logger.warning("  批量写入失败，改为逐条回退: {}", exc)

        inserted = 0
        errors = 0
        for row in rows:  # 逐条重试，避免单条脏数据拖垮整批
            try:
                mysql_conn.begin()
                cur = mysql_conn.cursor()
                try:
                    inserted += insert_rows_ignore(cur, target_table, col_list, common_cols, [row])
                finally:
                    cur.close()
                mysql_conn.commit()
            except Exception as exc:
                mysql_conn.rollback()
                errors += 1
                logger.warning(
                    "  单条写入失败 {}={}: {}",
                    _INSTITUTION_MATCH_COLUMN,
                    row.get(_INSTITUTION_MATCH_COLUMN),
                    exc,
                )
        return inserted, errors

    @staticmethod
    def _update_institution_rows_with_fallback(
        mysql_conn: Any,
        target_table: str,
        update_cols: list[str],
        rows: list[dict[str, Any]],
        logger: Logger,
    ) -> tuple[int, int]:
        """机构表按备案号批量更新；整批失败时逐条回退。"""
        if not rows:  # 本批无待更新行
            return 0, 0

        try:
            mysql_conn.begin()
            cur = mysql_conn.cursor()
            try:
                updated = update_rows_by_column(  # 按备案号批量 UPDATE
                    cur,
                    target_table,
                    _INSTITUTION_MATCH_COLUMN,
                    update_cols,
                    rows,
                )
            finally:
                cur.close()
            mysql_conn.commit()
            return updated, 0
        except Exception as exc:
            mysql_conn.rollback()
            logger.warning("  批量更新失败，改为逐条回退: {}", exc)

        updated = 0
        errors = 0
        for row in rows:  # 逐条重试更新
            try:
                mysql_conn.begin()
                cur = mysql_conn.cursor()
                try:
                    updated += update_rows_by_column(  # 单条回退更新
                        cur,
                        target_table,
                        _INSTITUTION_MATCH_COLUMN,
                        update_cols,
                        [row],
                    )
                finally:
                    cur.close()
                mysql_conn.commit()
            except Exception as exc:
                mysql_conn.rollback()
                errors += 1
                logger.warning(
                    "  单条更新失败 {}={}: {}",
                    _INSTITUTION_MATCH_COLUMN,
                    row.get(_INSTITUTION_MATCH_COLUMN),
                    exc,
                )
        return updated, errors

    @staticmethod
    def _sync_institution_table(
        cfg: SynCFDIConfig,
        source_db_path: str,
        source_table: str,
        target_table: str,
        logger: Logger,
        pbar_desc: str,
        chunk_size: int = _INSTITUTION_SYNC_CHUNK_SIZE,
    ) -> dict[str, int]:
        """同步 cfdi_institution：按备案号匹配，存在则更新列表字段。

        处理流程：
        1. 校验源/目标公共列含 ``registration_number``。
        2. 预加载 MySQL 已有备案号集合。
        3. 分页读取 SQLite，按备案号分流插入或更新。

        Args:
            cfg: worker 配置。
            source_db_path: 源 SQLite 路径。
            source_table: 源表名。
            target_table: 目标表名。
            logger: 日志对象。
            pbar_desc: 进度条描述。
            chunk_size: 每批读取条数。

        Returns:
            含 processed/inserted/updated/skipped/error 的统计字典。
        """
        src_conn = open_sqlite(source_db_path, cfg.busy_timeout_ms, cfg.use_wal_mode)  # 只读打开源 SQLite
        mysql_conn = connect_web_mysql(cfg)  # 连接 Web MySQL
        try:
            target_cols = load_mysql_columns(mysql_conn, target_table)  # 读取 MySQL 列定义
            source_cols = load_sqlite_columns(src_conn, source_table)  # 读取 SQLite 列定义
            if _INSTITUTION_MATCH_COLUMN not in source_cols:  # 源表缺少匹配列
                logger.error("  源表 {} 缺少 {} 列", source_table, _INSTITUTION_MATCH_COLUMN)
                return SynCFDIWorker._empty_institution_sync_result() | {"error": 1}

            common_cols = build_common_columns_ordered(target_cols, source_cols)  # 按目标表顺序取公共列
            if not common_cols or _INSTITUTION_MATCH_COLUMN not in common_cols:  # 公共列不可用
                logger.error(
                    "  公共列为空或缺少 {} 列: {} -> {}",
                    _INSTITUTION_MATCH_COLUMN,
                    source_table,
                    target_table,
                )
                return SynCFDIWorker._empty_institution_sync_result() | {"error": 1}

            update_cols = [col for col in _INSTITUTION_UPDATE_COLUMNS if col in common_cols]
            missing_update_cols = [col for col in _INSTITUTION_UPDATE_COLUMNS if col not in common_cols]
            if missing_update_cols:  # 部分更新列在 MySQL 侧不存在
                logger.warning("  以下更新列不在公共列中，将忽略: {}", missing_update_cols)
            if not update_cols:  # 无可写字段则无法 upsert
                logger.error("  无可更新列: {} -> {}", source_table, target_table)
                return SynCFDIWorker._empty_institution_sync_result() | {"error": 1}

            col_list = ", ".join(common_cols)
            stats = SynCFDIWorker._empty_institution_sync_result()
            total_rows = count_table_rows(src_conn, source_table)  # 源表总行数，供进度条使用
            existing_regs: set[str] = set()
            with mysql_conn.cursor() as mcur:
                safe_match = _safe_identifier(_INSTITUTION_MATCH_COLUMN, "列名")
                safe_target = _safe_identifier(target_table, "表名")
                mcur.execute(f"SELECT {safe_match} FROM {safe_target}")
                for row in mcur.fetchall():  # 预加载 MySQL 已有备案号
                    val = row.get(_INSTITUTION_MATCH_COLUMN) if isinstance(row, dict) else row[0]
                    if val:
                        existing_regs.add(str(val))

            last_id = 0

            with create_tqdm(total=total_rows, desc=pbar_desc, unit="条", ncols=120, leave=False, position=0) as pbar:
                while True:
                    rows = fetch_rows(src_conn, source_table, col_list, last_id, chunk_size)  # 按 id 分页读取源表
                    if not rows:  # 源表分页读完
                        break

                    batch = [dict(r) for r in rows]
                    last_id = max(int(r["id"]) for r in rows)

                    to_insert: list[dict[str, Any]] = []
                    to_update: list[dict[str, Any]] = []
                    skipped_in_batch = 0
                    for row in batch:  # 按备案号分流插入/更新
                        reg_no = SynCFDIWorker._extract_registration_number(row)  # 备案号作为 upsert 匹配键
                        if not reg_no:  # 无备案号无法匹配
                            skipped_in_batch += 1
                            continue
                        if reg_no in existing_regs:  # MySQL 已有则更新列表字段
                            to_update.append(row)
                        else:  # 新备案号整行插入
                            to_insert.append(row)

                    inserted, insert_errors = SynCFDIWorker._insert_institution_rows_with_fallback(  # 新备案号整行插入
                        mysql_conn,
                        target_table,
                        col_list,
                        common_cols,
                        to_insert,
                        logger,
                    )
                    updated, update_errors = SynCFDIWorker._update_institution_rows_with_fallback(  # 已有备案号更新列表字段
                        mysql_conn,
                        target_table,
                        update_cols,
                        to_update,
                        logger,
                    )

                    for row in to_insert:  # 本批新插入的备案号加入集合，供后续分页判断
                        reg_no = SynCFDIWorker._extract_registration_number(row)  # 备案号作为 upsert 匹配键
                        if reg_no:
                            existing_regs.add(reg_no)

                    stats["processed"] += len(batch)
                    stats["inserted"] += inserted
                    stats["updated"] += updated
                    stats["skipped"] += skipped_in_batch
                    stats["error"] += insert_errors + update_errors
                    pbar.update(len(batch))

            return stats
        except Exception as exc:
            logger.exception("  同步 cfdi_institution 失败({} -> {}): {}", source_table, target_table, exc)
            return SynCFDIWorker._empty_institution_sync_result() | {"error": 1}
        finally:
            mysql_conn.close()
            src_conn.close()

    @staticmethod
    def _check_table_mappings(
        cfg: SynCFDIConfig,
        source_db: Path,
        tables: list[TABLE_MAPPING],
    ) -> list[TableCheckResult]:
        """检查各映射的源表与目标表是否存在。

        Args:
            cfg: worker 配置。
            source_db: 源 SQLite 库路径。
            tables: ``(source_table, target_table)`` 列表。

        Returns:
            每张表的检查结果。
        """
        src_conn = open_sqlite(source_db, cfg.busy_timeout_ms, cfg.use_wal_mode)  # 只读打开源 SQLite
        mysql_conn = connect_web_mysql(cfg)  # 连接 Web MySQL 检查表是否存在
        try:
            results: list[TableCheckResult] = []
            for source_table, target_table in tables:  # 逐表检查源/目标是否存在
                results.append(
                    TableCheckResult(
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
    def _log_table_check(item: TableCheckResult, logger: Logger) -> None:
        """输出单张表的源/目标对比日志。"""
        if not item.source_exists:  # 源表缺失时仅报告目标侧状态
            logger.info("  源表：不存在，目标：{}", item.target_table if item.target_exists else "不存在")
            return
        if item.target_exists:  # 源表与目标表均存在
            logger.info("  源表：{}，目标：{}", item.source_table, item.target_table)
        else:  # 源表存在但 MySQL 目标表缺失
            logger.info("  源表：{}，目标：不存在", item.source_table)

    @staticmethod
    def _sync_one_mapped_table(
        cfg: SynCFDIConfig,
        source_db: Path,
        item: TableCheckResult,
        logger: Logger,
    ) -> dict[str, int]:
        """同步单张映射表并返回统计。

        Args:
            cfg: worker 配置。
            source_db: 源 SQLite 路径。
            item: 表映射检查结果。
            logger: 日志对象。

        Returns:
            同步统计字典。
        """
        pbar_desc = f"{item.source_table} -> {item.target_table}"
        if item.source_table == SynCFDIWorker._CFDI_INSTITUTION_TABLE:  # 机构表走备案号 upsert
            return SynCFDIWorker._sync_institution_table(  # 机构表按备案号 upsert
                cfg,
                str(source_db),
                item.source_table,
                item.target_table,
                logger,
                pbar_desc,
            )
        return sync_one_table(  # 其余表仍按 uid 去重插入
            cfg,
            str(source_db),
            item.source_table,
            item.target_table,
            logger,
            pbar_desc,
        )


if __name__ == "__main__":
    SynCFDIWorker.main()
