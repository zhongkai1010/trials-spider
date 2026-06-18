"""多表 SQLite -> MySQL 同步 Worker 公共步骤."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from common.base_worker import BaseWorker
from apps.syn_mysql.utils.mysql import connect_web_mysql, table_exists as mysql_table_exists, truncate_table
from apps.syn_mysql.utils.sqlite import open_sqlite, table_exists as sqlite_table_exists
from apps.syn_mysql.utils.sync import count_source_rows, sync_one_table

TABLE_MAPPING = tuple[str, str]


@dataclass
class TableCheckResult:
    """单张表的源/目标存在性检查结果."""

    source_table: str
    target_table: str
    source_exists: bool
    target_exists: bool


def build_same_name_mappings(table_names: tuple[str, ...] | list[str]) -> list[TABLE_MAPPING]:
    """将表名列表转为 (source, target) 同名映射列表."""
    return [(name, name) for name in table_names]


def check_table_mappings(
    cfg: Any,
    source_db: Path,
    tables: list[TABLE_MAPPING],
) -> list[TableCheckResult]:
    """检查各映射的源表与目标表是否存在.

    Args:
        cfg: worker 配置, 须含 busy_timeout_ms / use_wal_mode 及 web_db_* 字段
        source_db: 源 SQLite 库路径
        tables: (source_table, target_table) 列表

    Returns:
        每张表的检查结果
    """
    src_conn = open_sqlite(source_db, busy_timeout_ms=cfg.busy_timeout_ms, use_wal=cfg.use_wal_mode)
    mysql_conn = connect_web_mysql(cfg)
    try:
        results: list[TableCheckResult] = []
        for source_table, target_table in tables:
            results.append(
                TableCheckResult(
                    source_table=source_table,
                    target_table=target_table,
                    source_exists=sqlite_table_exists(src_conn, table_name=source_table),
                    target_exists=mysql_table_exists(mysql_conn, table_name=target_table),
                )
            )
        return results
    finally:
        mysql_conn.close()
        src_conn.close()


def log_table_check(item: TableCheckResult, logger: Any) -> None:
    """输出单张表的源/目标对比日志."""
    if not item.source_exists:
        logger.info("  源表：不存在，目标：{}", item.target_table if item.target_exists else "不存在")
        return
    if item.target_exists:
        logger.info("  源表：{}，目标：{}", item.source_table, item.target_table)
    else:
        logger.info("  源表：{}，目标：不存在", item.source_table)


def run_sqlite_mysql_table_sync(
    worker: BaseWorker,
    cfg: Any,
    source_db: Path,
    tables: list[TABLE_MAPPING],
    skip_if_columns_by_table: dict[str, list[str]] | None = None,
    clear_target_tables: set[str] | None = None,
) -> dict[str, Any]:
    """执行步骤2~N: 检查表映射并按表同步.

    Args:
        worker: BaseWorker 实例, 用于 self.step
        cfg: worker 配置
        source_db: 源 SQLite 库路径
        tables: (source_table, target_table) 列表
        skip_if_columns_by_table: 按源表名指定的额外去重列，
            例如 {"trials_institution": ["name"]}
        clear_target_tables: 同步前需清空目标表的源表名集合，
            例如 {"trials_institution_similarity"}

    Returns:
        标准 Worker 结果 dict
    """
    with worker.step(n=2, desc="检查目标表是否存在"):
        check_results = check_table_mappings(cfg=cfg, source_db=source_db, tables=tables)
        for item in check_results:
            log_table_check(item=item, logger=worker.logger)

    total_all = 0
    inserted_all = 0
    skipped_all = 0
    error_all = 0

    for step_idx, item in enumerate(check_results, start=3):
        step_desc = f"同步 {item.source_table} -> {item.target_table}"
        with worker.step(n=step_idx, desc=step_desc):
            if not item.target_exists:
                worker.logger.warning("  目标表不存在，跳过同步")
                continue
            if not item.source_exists:
                worker.logger.warning("  源表不存在，跳过同步")
                continue

            # 同步前清空目标表
            clear_set = clear_target_tables or set()
            if item.source_table in clear_set:
                mysql_conn = connect_web_mysql(cfg)
                try:
                    deleted = truncate_table(conn=mysql_conn, table_name=item.target_table)
                    worker.logger.info("  已清空目标表 {}: {} 条", item.target_table, deleted)
                finally:
                    mysql_conn.close()

            pending = count_source_rows(db_path=str(source_db), table_name=item.source_table, cfg=cfg, logger=worker.logger)
            total_all += pending
            if pending <= 0:
                worker.logger.info("  源表总数: {}, 新增: 0, 跳过: 0", pending)
                worker.logger.info("  无需处理，跳过执行")
                continue

            extra_cols = (skip_if_columns_by_table or {}).get(item.source_table)
            stats = sync_one_table(
                cfg=cfg,
                source_db_path=str(source_db),
                source_table=item.source_table,
                target_table=item.target_table,
                logger=worker.logger,
                pbar_desc=f"{item.source_table} -> {item.target_table}",
                skip_if_columns=extra_cols,
            )
            inserted = int(stats.get("inserted", 0) or 0)
            skipped = int(stats.get("skipped", 0) or 0)
            inserted_all += inserted
            skipped_all += skipped
            error_all += int(stats.get("error", 0) or 0)
            worker.logger.info(
                "  源表总数: {}, 新增: {}, 跳过: {}",
                pending,
                inserted,
                skipped,
            )

    summary_step = len(tables) + 3
    with worker.step(n=summary_step, desc="汇总结果", end_division=False):
        worker.logger.info(
            "  总待处理: {}, 插入: {}, 跳过: {}, 失败: {}",
            total_all,
            inserted_all,
            skipped_all,
            error_all,
        )

    return worker.make_result(total=total_all, inserted=inserted_all, skipped=skipped_all, error=error_all)
