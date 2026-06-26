"""多表 SQLite -> MySQL 同步 Worker 公共步骤."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from apps.syn_mysql.utils.mysql import (
    connect_web_mysql,
    create_table_like,
    swap_tables,
    table_exists as mysql_table_exists,
    truncate_table,
)
from apps.syn_mysql.utils.sqlite import open_sqlite, table_exists as sqlite_table_exists
from apps.syn_mysql.utils.sync import count_source_rows, sync_one_table
from apps.syn_mysql.utils.types import TABLE_MAPPING, TableCheckResult, build_same_name_mappings  # noqa: F401
from common.base_worker import BaseWorker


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
    swap_target_tables: set[str] | None = None,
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
        swap_target_tables: 使用 staging 表原子交换的源表名集合，
            与 clear_target_tables 互斥，优先使用 swap。
            同步到 staging 表后原子交换，消除数据空窗。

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

            swap_set = swap_target_tables or set()
            clear_set = clear_target_tables or set()
            # 决定实际同步的目标表名：swap 表使用 staging 表
            actual_target = item.target_table
            if item.source_table in swap_set:
                actual_target = f"{item.target_table}_new"
                mysql_conn = connect_web_mysql(cfg)
                try:
                    create_table_like(conn=mysql_conn, source_table=item.target_table, target_table=actual_target)
                    worker.logger.info("  已创建 staging 表: {}", actual_target)
                finally:
                    mysql_conn.close()
            elif item.source_table in clear_set:
                # 同步前清空目标表（非 swap 模式）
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
                target_table=actual_target,
                logger=worker.logger,
                pbar_desc=f"{item.source_table} -> {actual_target}",
                skip_if_columns=extra_cols,
            )
            inserted = stats.get("inserted", 0) or 0
            skipped = stats.get("skipped", 0) or 0
            inserted_all += inserted
            skipped_all += skipped
            error_all += stats.get("error", 0) or 0

            # swap 表同步完成后原子交换
            if item.source_table in swap_set:
                mysql_conn = connect_web_mysql(cfg)
                try:
                    swap_tables(conn=mysql_conn, staging_table=actual_target, target_table=item.target_table)
                    worker.logger.info("  已原子交换: {} -> {}", actual_target, item.target_table)
                finally:
                    mysql_conn.close()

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
