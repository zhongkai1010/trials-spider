"""多表 MySQL -> SQLite 同步 Worker 公共步骤。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from common.base_worker import BaseWorker
from utils.mysql import connect_web_mysql, table_exists as mysql_table_exists
from utils.sqlite import open_sqlite, table_exists as sqlite_table_exists
from utils.sync import count_source_rows, sync_one_table

TABLE_MAPPING = tuple[str, str]


@dataclass
class TableCheckResult:
    """单张表的源/目标存在性检查结果。"""

    source_table: str
    target_table: str
    source_exists: bool
    target_exists: bool


def build_same_name_mappings(table_names: tuple[str, ...] | list[str]) -> list[TABLE_MAPPING]:
    """将表名列转为 (source, target) 同名映射列表。"""
    return [(name, name) for name in table_names]


def check_table_mappings(
    cfg: Any,
    target_db: Path,
    tables: list[TABLE_MAPPING],
) -> list[TableCheckResult]:
    """检查各映射的源表与目标表是否存在。

    Args:
        cfg: worker 配置, 须含 busy_timeout_ms / use_wal_mode 及 web_db_* 字段
        target_db: 目标 SQLite 库路径
        tables: (source_table, target_table) 列表

    Returns:
        每张表的检查结果
    """
    mysql_conn = connect_web_mysql(cfg)
    sqlite_conn = open_sqlite(target_db, busy_timeout_ms=cfg.busy_timeout_ms, use_wal=cfg.use_wal_mode)
    try:
        results: list[TableCheckResult] = []
        for source_table, target_table in tables:
            results.append(
                TableCheckResult(
                    source_table=source_table,
                    target_table=target_table,
                    source_exists=mysql_table_exists(mysql_conn, table_name=source_table),
                    target_exists=sqlite_table_exists(sqlite_conn, table_name=target_table),
                )
            )
        return results
    finally:
        mysql_conn.close()
        sqlite_conn.close()


def log_table_check(item: TableCheckResult, logger: Any) -> None:
    """输出单张表的源/目标对比日志。"""
    if not item.source_exists:
        logger.info("  源表：不存在，目标：%s", item.target_table if item.target_exists else "不存在")
        return
    if item.target_exists:
        logger.info("  源表：%s，目标：%s", item.source_table, item.target_table)
    else:
        logger.info("  源表：%s，目标：不存在", item.source_table)


def run_mysql_sqlite_table_sync(
    worker: BaseWorker,
    cfg: Any,
    target_db: Path,
    tables: list[TABLE_MAPPING],
    skip_if_columns_by_table: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """执行步骤2~N: 检查表映射并按表同步。

    Args:
        worker: BaseWorker 实例, 用于 self.step
        cfg: worker 配置
        target_db: 目标 SQLite 库路径
        tables: (source_table, target_table) 列表
        skip_if_columns_by_table: 按源表名指定的额外去重列

    Returns:
        标准 Worker 结果 dict
    """
    with worker.step(n=2, desc="检查源目标表是否存在"):
        check_results = check_table_mappings(cfg=cfg, target_db=target_db, tables=tables)
        for item in check_results:
            log_table_check(item=item, logger=worker.logger)

    total_all = 0
    inserted_all = 0
    skipped_all = 0
    error_all = 0

    for step_idx, item in enumerate(check_results, start=3):
        step_desc = f"同步 {item.source_table} -> {item.target_table}"
        with worker.step(n=step_idx, desc=step_desc):
            if not item.target_exists:                   # 目标 SQLite 表不存在，跳过
                worker.logger.warning("  目标表不存在，跳过同步")
                continue
            if not item.source_exists:                   # 源 MySQL 表不存在，跳过
                worker.logger.warning("  源表不存在，跳过同步")
                continue

            pending = count_source_rows(cfg=cfg, source_table=item.source_table, logger=worker.logger)
            total_all += pending
            if pending <= 0:                             # 无数据需要同步
                worker.logger.info("  源表总行数: %d, 新增: 0, 跳过: 0", pending)
                continue

            extra_cols = (skip_if_columns_by_table or {}).get(item.source_table)
            stats = sync_one_table(
                cfg=cfg,
                target_db_path=str(target_db),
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
                "  源表总行数: %d, 新增: %d, 跳过: %d",
                pending,
                inserted,
                skipped,
            )

    summary_step = len(tables) + 3
    with worker.step(n=summary_step, desc="汇总结果", end_division=False):
        worker.logger.info(
            "  总待处理: %d, 插入: %d, 跳过: %d, 失败: %d",
            total_all,
            inserted_all,
            skipped_all,
            error_all,
        )

    return worker.make_result(total=total_all, inserted=inserted_all, skipped=skipped_all, error=error_all)
