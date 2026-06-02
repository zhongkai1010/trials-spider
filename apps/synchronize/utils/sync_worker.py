"""多表 SQLite -> MySQL 同步 Worker 公共步骤."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

from common.base_worker import BaseWorker
from utils.mysql import connect_web_mysql, table_exists as mysql_table_exists
from utils.sqlite import open_sqlite, table_exists as sqlite_table_exists
from utils.sync import count_source_rows, sync_one_table

TABLE_MAPPING = Tuple[str, str]


@dataclass
class TableCheckResult:
    """单张表的源/目标存在性检查结果."""

    source_table: str
    target_table: str
    source_exists: bool
    target_exists: bool


def build_same_name_mappings(table_names: Tuple[str, ...] | List[str]) -> List[TABLE_MAPPING]:
    """将表名列表转为 (source, target) 同名映射列表."""
    return [(name, name) for name in table_names]


def check_table_mappings(
    cfg: Any,
    source_db: Path,
    tables: List[TABLE_MAPPING],
) -> List[TableCheckResult]:
    """检查各映射的源表与目标表是否存在.

    Args:
        cfg: worker 配置, 须含 busy_timeout_ms / use_wal_mode 及 web_db_* 字段
        source_db: 源 SQLite 库路径
        tables: (source_table, target_table) 列表

    Returns:
        每张表的检查结果
    """
    src_conn = open_sqlite(source_db, cfg.busy_timeout_ms, cfg.use_wal_mode)
    mysql_conn = connect_web_mysql(cfg)
    try:
        results: List[TableCheckResult] = []
        for source_table, target_table in tables:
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


def log_table_check(item: TableCheckResult, logger: Any) -> None:
    """输出单张表的源/目标对比日志."""
    if not item.source_exists:
        logger.info("  源表：不存在，目标：%s", item.target_table if item.target_exists else "不存在")
        return
    if item.target_exists:
        logger.info("  源表：%s，目标：%s", item.source_table, item.target_table)
    else:
        logger.info("  源表：%s，目标：不存在", item.source_table)


def run_sqlite_mysql_table_sync(
    worker: BaseWorker,
    cfg: Any,
    source_db: Path,
    tables: List[TABLE_MAPPING],
) -> Dict[str, Any]:
    """执行步骤2~N: 检查表映射并按表同步.

    Args:
        worker: BaseWorker 实例, 用于 self.step
        cfg: worker 配置
        source_db: 源 SQLite 库路径
        tables: (source_table, target_table) 列表

    Returns:
        标准 Worker 结果 dict
    """
    with worker.step(2, "检查目标表是否存在"):
        check_results = check_table_mappings(cfg, source_db, tables)
        for item in check_results:
            log_table_check(item, worker.logger)

    total_all = 0
    inserted_all = 0
    skipped_all = 0
    error_all = 0

    for step_idx, item in enumerate(check_results, start=3):
        step_desc = f"同步 {item.source_table} -> {item.target_table}"
        with worker.step(step_idx, step_desc):
            if not item.target_exists:
                worker.logger.info("  目标表不存在，跳过同步")
                continue
            if not item.source_exists:
                worker.logger.info("  源表不存在，跳过同步")
                continue

            pending = count_source_rows(str(source_db), item.source_table, cfg, worker.logger)
            total_all += pending
            if pending <= 0:
                worker.logger.info("  源表总数: %d, 新增: 0, 跳过: 0", pending)
                worker.logger.info("  无需处理，跳过执行")
                continue

            stats = sync_one_table(
                cfg,
                str(source_db),
                item.source_table,
                item.target_table,
                worker.logger,
                f"{item.source_table} -> {item.target_table}",
            )
            inserted = int(stats.get("inserted", 0) or 0)
            skipped = int(stats.get("skipped", 0) or 0)
            inserted_all += inserted
            skipped_all += skipped
            error_all += int(stats.get("error", 0) or 0)
            worker.logger.info(
                "  源表总数: %d, 新增: %d, 跳过: %d",
                pending,
                inserted,
                skipped,
            )

    summary_step = len(tables) + 3
    with worker.step(summary_step, "汇总结果", end_division=False):
        worker.logger.info(
            "  总待处理: %d, 插入: %d, 跳过: %d, 失败: %d",
            total_all,
            inserted_all,
            skipped_all,
            error_all,
        )

    return worker.make_result(total_all, inserted_all, skipped_all, error_all)
