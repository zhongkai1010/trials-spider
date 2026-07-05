"""syn_mysql 表同步执行工具。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from apps.syn_mysql.utils.mysql import connect_web_mysql, truncate_table
from apps.syn_mysql.utils.mysql import load_columns as load_mysql_columns
from apps.syn_mysql.utils.sqlite import count_table_rows, fetch_rows, open_sqlite
from apps.syn_mysql.utils.sqlite import load_columns as load_sqlite_columns
from apps.syn_mysql.utils.table_sync_keys import build_key, fetch_existing_keys
from apps.syn_mysql.utils.table_sync_models import (
    SYNC_CHUNK_SIZE,
    SYNC_UPDATE_EXCLUDE_COLUMNS,
    ColumnPlan,
    TableSyncSpec,
    empty_sync_result,
)
from apps.syn_mysql.utils.table_sync_write import insert_rows_with_fallback, update_rows_with_fallback
from common.log import Logger
from common.mysql import build_common_columns_ordered
from common.tqdm import create_tqdm


def execute_table_sync(
    cfg: Any,
    source_db_path: str | Path,
    spec: TableSyncSpec,
    logger: Logger,
    pbar_desc: str,
    chunk_size: int = SYNC_CHUNK_SIZE,
) -> dict[str, int]:
    """按表策略执行 SQLite 到 MySQL 的同步。

    处理流程：
    1. 校验源表和目标表公共字段，并生成插入/更新字段计划。
    2. 按需清空目标表全部数据。
    3. 预加载目标表已有匹配键，支持单字段或多字段匹配。
    4. 分页读取 SQLite 源表，根据策略分流为新增、更新或跳过。
    5. 执行批量写入/更新，失败时逐条回退并统计错误。

    Args:
        cfg: Worker 配置，须包含 SQLite 与 MySQL 连接字段。
        source_db_path: 源 SQLite 数据库路径。
        spec: 单表同步策略。
        logger: Worker 日志对象。
        pbar_desc: 进度条描述。
        chunk_size: 每批读取行数。

    Returns:
        含 processed/inserted/updated/skipped/error 的同步统计。
    """
    src_conn = open_sqlite(source_db_path, cfg.busy_timeout_ms, cfg.use_wal_mode)  # 打开源 SQLite 读取数据
    mysql_conn = connect_web_mysql(cfg)  # 连接目标 MySQL 写入数据
    try:
        plan = build_column_plan(src_conn, mysql_conn, spec, logger)  # 生成字段对齐与更新计划
        if plan is None:  # 字段不满足策略时终止当前表同步
            return empty_sync_result(error=1)

        if spec.clear_before_sync:  # 全量同步表先清空目标表，避免旧数据残留
            clear_target_table(mysql_conn, spec.target_table, logger)

        existing_keys = fetch_existing_keys(mysql_conn, spec.target_table, spec.match_columns)  # 预加载目标匹配键
        stats = empty_sync_result()
        total_rows = count_table_rows(src_conn, spec.source_table)  # 获取源表总数用于进度条
        last_id = 0

        with create_tqdm(total=total_rows, desc=pbar_desc, unit="条", ncols=120, leave=False, position=0) as pbar:
            while True:
                rows = fetch_rows(src_conn, spec.source_table, plan.read_col_list, last_id, chunk_size)  # 按 id 分页读取源表
                if not rows:  # 源表分页读取完成
                    break

                batch = [dict(row) for row in rows]
                last_id = max(row["id"] for row in batch)
                to_insert, to_update, skipped = split_batch_rows(spec, batch, existing_keys)  # 按策略拆分本批数据
                inserted, insert_errors = insert_rows_with_fallback(
                    mysql_conn,
                    spec.target_table,
                    plan.insert_col_list,
                    plan.common_cols,
                    to_insert,
                    logger,
                    spec.match_columns,
                )
                updated, update_errors = update_rows_with_fallback(
                    mysql_conn,
                    spec.target_table,
                    spec.match_columns,
                    plan.update_cols,
                    to_update,
                    logger,
                )

                for row in to_insert:  # 新增键加入内存集合，避免后续分页重复插入
                    key = build_key(row, spec.match_columns)
                    if key:
                        existing_keys.add(key)

                stats["processed"] += len(batch)
                stats["inserted"] += inserted
                stats["updated"] += updated
                stats["skipped"] += skipped
                stats["error"] += insert_errors + update_errors
                pbar.update(len(batch))

        return stats
    except Exception as exc:
        logger.exception("  策略同步表失败({} -> {}): {}", spec.source_table, spec.target_table, exc)
        return empty_sync_result(error=1)
    finally:
        mysql_conn.close()
        src_conn.close()


def build_column_plan(
    src_conn: Any,
    mysql_conn: Any,
    spec: TableSyncSpec,
    logger: Logger,
) -> ColumnPlan | None:
    """构建单表字段同步计划。

    处理流程：
    1. 读取源表和目标表字段，并按目标表顺序取公共字段。
    2. 校验匹配字段与必需字段必须同时存在于源表和公共字段中。
    3. 根据策略生成可更新字段。

    Args:
        src_conn: SQLite 连接。
        mysql_conn: MySQL 连接。
        spec: 单表同步策略。
        logger: Worker 日志对象。

    Returns:
        字段计划；字段不满足策略时返回 None。
    """
    target_cols = load_mysql_columns(mysql_conn, spec.target_table)  # 读取目标表字段顺序
    source_cols = load_sqlite_columns(src_conn, spec.source_table)  # 读取源表字段集合
    common_cols = build_common_columns_ordered(target_cols, source_cols)  # 按目标表顺序生成公共字段
    required_cols = tuple(dict.fromkeys((*spec.match_columns, *spec.required_columns)))

    missing_required = [col for col in required_cols if col not in source_cols or col not in common_cols]
    if missing_required:  # 策略所需字段缺失时不能继续同步
        logger.error(
            "  公共列缺少策略必需字段: {} -> {}, missing={}",
            spec.source_table,
            spec.target_table,
            missing_required,
        )
        return None

    if not common_cols:  # 源表与目标表无公共字段时无法写入
        logger.error("  公共列为空: {} -> {}", spec.source_table, spec.target_table)
        return None

    update_cols = resolve_update_columns(spec, common_cols, logger)  # 根据策略生成更新字段
    if spec.mode == "upsert" and not update_cols:  # upsert 没有更新字段时策略无效
        logger.error("  无可更新列: {} -> {}", spec.source_table, spec.target_table)
        return None

    read_cols = list(common_cols)
    if "id" not in read_cols and "id" in source_cols:  # 分页需要源表 id，即使目标表没有也要读取
        read_cols.append("id")

    return ColumnPlan(
        common_cols=common_cols,
        read_col_list=", ".join(read_cols),
        insert_col_list=", ".join(common_cols),
        update_cols=update_cols,
    )


def resolve_update_columns(spec: TableSyncSpec, common_cols: list[str], logger: Logger) -> list[str]:
    """解析 upsert 策略的更新字段。

    Args:
        spec: 单表同步策略。
        common_cols: 源表和目标表的公共字段。
        logger: Worker 日志对象。

    Returns:
        可用于 UPDATE 的字段列表。
    """
    if spec.update_columns:  # 策略显式指定更新字段时按指定顺序过滤
        update_cols = [col for col in spec.update_columns if col in common_cols and col not in spec.match_columns]
        missing_update_cols = [col for col in spec.update_columns if col not in common_cols]
        if missing_update_cols:  # 部分更新字段不存在时仅忽略并提示
            logger.warning("  以下更新列不在公共列中，将忽略: {}", missing_update_cols)
        return update_cols

    return [col for col in common_cols if col not in SYNC_UPDATE_EXCLUDE_COLUMNS and col not in spec.match_columns]


def clear_target_table(mysql_conn: Any, target_table: str, logger: Logger) -> None:
    """清空目标表全部数据。

    Args:
        mysql_conn: MySQL 连接。
        target_table: 目标表名。
        logger: Worker 日志对象。
    """
    deleted = truncate_table(mysql_conn, target_table)  # 同步前清空目标表，适用于源表全量重算场景
    logger.info("  已清空目标表 {}: {} 条", target_table, deleted)


def split_batch_rows(
    spec: TableSyncSpec,
    batch: list[dict[str, Any]],
    existing_keys: set[tuple[str, ...]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    """按同步策略拆分本批新增、更新和跳过数据。

    Args:
        spec: 单表同步策略。
        batch: 当前 SQLite 分页数据。
        existing_keys: 目标表已有匹配键集合。

    Returns:
        ``(待插入行, 待更新行, 跳过行数)``。
    """
    to_insert: list[dict[str, Any]] = []
    to_update: list[dict[str, Any]] = []
    skipped = 0

    for row in batch:  # 每行按匹配键判断插入、更新或跳过
        key = build_key(row, spec.match_columns)
        if not key:  # 匹配键为空时无法可靠同步
            skipped += 1
            continue
        if key in existing_keys and spec.mode == "upsert":  # upsert 模式下已有键转为更新
            to_update.append(row)
            continue
        if key in existing_keys:  # 只插入缺失模式下已有键直接跳过
            skipped += 1
            continue
        to_insert.append(row)

    return to_insert, to_update, skipped
