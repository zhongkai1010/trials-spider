"""syn_sqlite 共享同步函数：MySQL → SQLite 批量同步。"""

from __future__ import annotations

import logging
from typing import Any

from common.tqdm import create_tqdm

from .mysql import (
    build_common_columns,
    connect_web_mysql,
    fetch_existing_sync_guids,
    fetch_rows as fetch_mysql_rows,
    load_columns as load_mysql_columns,
)
from .sqlite import insert_rows_ignore, load_columns as load_sqlite_columns, open_sqlite, table_exists as sqlite_table_exists

CHUNK_SIZE = 1000


def _empty_result() -> dict[str, int]:
    """返回空统计字典。"""
    return {"processed": 0, "inserted": 0, "skipped": 0, "error": 0}


def _insert_rows_with_fallback(
    sqlite_conn: Any,
    target_table: str,
    common_cols: list[str],
    rows: list[dict[str, Any]],
    logger: logging.Logger,
) -> tuple[int, int]:
    """批量写入失败时逐条回退，避免单条脏数据导致整批丢失。

    Args:
        sqlite_conn: SQLite 连接。
        target_table: 目标表名。
        common_cols: 公共列。
        rows: 待写入行。
        logger: 日志记录器。

    Returns:
        (写入数, 错误数)
    """
    if not rows:
        return 0, 0

    try:
        inserted = insert_rows_ignore(sqlite_conn, target_table, common_cols, rows)
        return inserted, 0
    except Exception as exc:
        logger.warning("  批量写入失败，改为逐条回退: %s", exc)

    # 逐条回退：确保仅脏数据丢失而非整批
    inserted = 0
    errors = 0
    for row in rows:
        try:
            insert_rows_ignore(sqlite_conn, target_table, common_cols, [row])
            inserted += 1
        except Exception as exc:
            errors += 1
            logger.warning(
                "  单条写入失败 sync_guid=%s: %s",
                str(row.get("sync_guid") or "").strip(),
                exc,
            )
    return inserted, errors


def sync_one_table(
    cfg: Any,
    target_db_path: str,
    source_table: str,
    target_table: str,
    logger: logging.Logger,
    pbar_desc: str,
    chunk_size: int = CHUNK_SIZE,
    skip_if_columns: list[str] | None = None,
) -> dict[str, int]:
    """通用同步：源 MySQL → 目标 SQLite（按 sync_guid 去重）。

    从 MySQL ``source_table`` 分页读取全量行，
    若 ``sync_guid`` 已存在于 SQLite ``target_table`` 则跳过，否则写入。

    Args:
        cfg: worker 配置对象（须包含 web_db_* 字段和 busy_timeout_ms/use_wal_mode）。
        target_db_path: 目标 SQLite 数据库路径。
        source_table: 源 MySQL 表名。
        target_table: 目标 SQLite 表名。
        logger: 日志记录器。
        pbar_desc: 进度条描述文本。
        chunk_size: 每批处理行数。
        skip_if_columns: 额外去重列名列表，若这些列的值已在目标表中存在则跳过该行。

    Returns:
        {"processed": int, "inserted": int, "skipped": int, "error": int}
    """
    mysql_conn = connect_web_mysql(cfg)
    try:
        # 按源 MySQL 表顺序加载列名（目标 SQLite 保持相同列顺序）
        source_cols = load_mysql_columns(mysql_conn, source_table)
        if not source_cols:
            logger.error("  源表 %s 无列，跳过", source_table)
            return _empty_result()
        common_cols = source_cols
        if "sync_guid" not in common_cols:
            logger.error("  源表 %s 缺少 sync_guid 列", source_table)
            return {"processed": 0, "inserted": 0, "skipped": 0, "error": 1}

        extra_cols = [c for c in (skip_if_columns or []) if c in common_cols]
        if skip_if_columns and not extra_cols:
            logger.warning(
                "  skip_if_columns 中的列不在公共列中，将忽略: %s",
                skip_if_columns,
            )

        col_list = ", ".join(common_cols)
        stats = _empty_result()
        total_rows = count_table_rows(mysql_conn, source_table)
        offset = 0

        with create_tqdm(total=total_rows, desc=pbar_desc, unit="条", ncols=120, leave=False, position=0) as pbar:
            while True:
                rows = fetch_mysql_rows(mysql_conn, source_table, col_list, offset, chunk_size)
                if not rows:
                    break

                batch = [dict(r) for r in rows]
                offset += len(batch)

                # 打开 SQLite 连接，检查已存在 sync_guid
                sqlite_conn = open_sqlite(target_db_path, cfg.busy_timeout_ms, cfg.use_wal_mode)
                try:
                    guids = [str(r.get("sync_guid") or "").strip() for r in batch]
                    existing = fetch_existing_sync_guids(sqlite_conn, target_table, guids)

                    to_insert: list[dict[str, Any]] = []
                    for r in batch:
                        guid = str(r.get("sync_guid") or "").strip()
                        if not guid or guid in existing:
                            continue
                        to_insert.append(r)

                    skipped_in_batch = len(batch) - len(to_insert)
                finally:
                    sqlite_conn.close()

                # 写入新增行
                inserted, errors = _insert_rows_with_fallback(
                    sqlite_conn=open_sqlite(target_db_path, cfg.busy_timeout_ms, cfg.use_wal_mode),
                    target_table=target_table,
                    common_cols=common_cols,
                    rows=to_insert,
                    logger=logger,
                )

                stats["processed"] += len(batch)
                stats["inserted"] += inserted
                stats["skipped"] += skipped_in_batch
                stats["error"] += errors
                pbar.update(len(batch))

        return stats
    except Exception as exc:
        logger.exception("  同步表失败(%s -> %s): %s", source_table, target_table, exc)
        return {"processed": 0, "inserted": 0, "skipped": 0, "error": 1}
    finally:
        mysql_conn.close()


def count_table_rows(conn: Any, table_name: str) -> int:
    """统计 MySQL 表总行数。

    Args:
        conn: MySQL 连接。
        table_name: 表名。

    Returns:
        总行数，表不存在时返回 0。
    """
    try:
        from .mysql import count_table_rows as _count
        return _count(conn, table_name)
    except Exception:
        return 0


def count_source_rows(
    cfg: Any,
    source_table: str,
    logger: logging.Logger,
) -> int:
    """统计源 MySQL 表总行数（表不存在时返回 0）。

    Args:
        cfg: worker 配置。
        source_table: 源表名。
        logger: 日志记录器。

    Returns:
        总行数。
    """
    conn = connect_web_mysql(cfg)
    try:
        return count_table_rows(conn, source_table)
    except Exception as exc:
        logger.warning("  统计失败（表可能未创建）: %s, err=%s", source_table, exc)
        return 0
    finally:
        conn.close()
