"""syn_sqlite 表同步检查工具。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from apps.syn_sqlite.utils.mysql import connect_web_mysql, count_table_rows
from apps.syn_sqlite.utils.mysql import table_exists as mysql_table_exists
from apps.syn_sqlite.utils.sqlite import open_sqlite
from apps.syn_sqlite.utils.sqlite import table_exists as sqlite_table_exists
from apps.syn_sqlite.utils.table_sync_models import TableCheckResult, TableSyncSpec
from common.log import Logger


def check_table_specs(cfg: Any, target_db: Path, specs: list[TableSyncSpec]) -> list[TableCheckResult]:
    """检查表策略中的源 MySQL 表与目标 SQLite 表是否存在。

    处理流程：
    1. 打开源 MySQL 与目标 SQLite 连接。
    2. 按策略声明逐表检查源表和目标表存在性。
    3. 返回与 Worker 步骤兼容的检查结果列表。

    Args:
        cfg: Worker 配置，须包含 MySQL 与 SQLite 连接字段。
        target_db: 目标 SQLite 数据库路径。
        specs: 表同步策略列表。

    Returns:
        每张表的源/目标存在性检查结果。
    """
    mysql_conn = connect_web_mysql(cfg)  # 连接源库用于检查 MySQL 表
    sqlite_conn = open_sqlite(target_db, cfg.busy_timeout_ms, cfg.use_wal_mode)  # 打开目标库用于检查 SQLite 表
    try:
        results: list[TableCheckResult] = []
        for spec in specs:  # 每张策略表都独立检查，便于 Worker 按表跳过
            results.append(
                TableCheckResult(
                    source_table=spec.source_table,
                    target_table=spec.target_table,
                    source_exists=mysql_table_exists(mysql_conn, spec.source_table),
                    target_exists=sqlite_table_exists(sqlite_conn, spec.target_table),
                )
            )
        return results
    finally:
        sqlite_conn.close()
        mysql_conn.close()


def log_table_check(item: TableCheckResult, logger: Logger) -> None:
    """输出单张表的源/目标检查结果。

    Args:
        item: 表存在性检查结果。
        logger: Worker 日志对象。
    """
    if not item.source_exists:  # 源表缺失时仅报告目标侧状态
        logger.info("  源表：不存在，目标：{}", item.target_table if item.target_exists else "不存在")
        return
    if item.target_exists:  # 源表与目标表均存在
        logger.info("  源表：{}，目标：{}", item.source_table, item.target_table)
        return
    logger.info("  源表：{}，目标：不存在", item.source_table)


def count_source_rows(cfg: Any, source_table: str, logger: Logger) -> int:
    """统计源 MySQL 表总行数。

    Args:
        cfg: Worker 配置，须包含 MySQL 连接字段。
        source_table: 源表名。
        logger: Worker 日志对象。

    Returns:
        源表行数；统计失败时返回 0。
    """
    conn = connect_web_mysql(cfg)  # 单独连接源库统计行数，避免影响主同步连接
    try:
        return count_table_rows(conn, source_table)
    except Exception as exc:
        logger.warning("  统计失败（表可能未创建）: {}, err={}", source_table, exc)
        return 0
    finally:
        conn.close()
