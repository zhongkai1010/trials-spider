"""syn_mysql 表同步检查工具。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from apps.syn_mysql.utils.mysql import connect_web_mysql
from apps.syn_mysql.utils.mysql import table_exists as mysql_table_exists
from apps.syn_mysql.utils.sqlite import count_table_rows, open_sqlite
from apps.syn_mysql.utils.sqlite import table_exists as sqlite_table_exists
from apps.syn_mysql.utils.table_sync_models import TableCheckResult, TableSyncSpec
from common.log import Logger


def check_table_specs(cfg: Any, source_db: Path, specs: list[TableSyncSpec]) -> list[TableCheckResult]:
    """检查表策略中的源表与目标表是否存在。

    处理流程：
    1. 打开源 SQLite 与目标 MySQL 连接。
    2. 按策略声明逐表检查源表和目标表存在性。
    3. 返回与 Worker 步骤兼容的检查结果列表。

    Args:
        cfg: Worker 配置，须包含 SQLite 与 MySQL 连接字段。
        source_db: 源 SQLite 数据库路径。
        specs: 表同步策略列表。

    Returns:
        每张表的源/目标存在性检查结果。
    """
    src_conn = open_sqlite(source_db, cfg.busy_timeout_ms, cfg.use_wal_mode)  # 打开源库用于检查表存在性
    mysql_conn = connect_web_mysql(cfg)  # 连接目标库用于检查目标表
    try:
        results: list[TableCheckResult] = []
        for spec in specs:  # 每张策略表都独立检查，便于 Worker 按表跳过
            results.append(
                TableCheckResult(
                    source_table=spec.source_table,
                    target_table=spec.target_table,
                    source_exists=sqlite_table_exists(src_conn, spec.source_table),
                    target_exists=mysql_table_exists(mysql_conn, spec.target_table),
                )
            )
        return results
    finally:
        mysql_conn.close()
        src_conn.close()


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


def count_source_rows(db_path: str | Path, table_name: str, cfg: Any, logger: Logger) -> int:
    """统计源 SQLite 表总行数。

    Args:
        db_path: 源 SQLite 数据库路径。
        table_name: 源表名。
        cfg: Worker 配置，须包含 SQLite 连接字段。
        logger: Worker 日志对象。

    Returns:
        源表行数；统计失败时返回 0。
    """
    conn = open_sqlite(db_path, cfg.busy_timeout_ms, False)  # 只读统计源表行数，避免影响主同步连接
    try:
        return count_table_rows(conn, table_name)
    except Exception as exc:
        logger.warning("  统计失败（表可能未创建）: {}, err={}", table_name, exc)
        return 0
    finally:
        conn.close()
