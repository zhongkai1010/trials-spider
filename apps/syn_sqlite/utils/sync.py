"""syn_sqlite 共享同步函数：MySQL → SQLite 批量同步。"""

from __future__ import annotations

import logging
from typing import Any

from common.mysql import UID_COLUMN, build_common_columns_ordered
from common.tqdm import create_tqdm

from .mysql import (
    connect_web_mysql,
    fetch_rows as fetch_mysql_rows,
    load_columns as load_mysql_columns,
)
from .sqlite import (
    fetch_existing_column_values,
    insert_rows_ignore,
    load_columns as load_sqlite_columns,
    open_sqlite,
)

CHUNK_SIZE = 1000


def _empty_result() -> dict[str, int]:
    """返回空统计字典。"""
    return {"processed": 0, "inserted": 0, "skipped": 0, "error": 0}


def _extract_uid(row: dict[str, Any]) -> str:
    return str(row.get(UID_COLUMN) or "").strip()


def _insert_rows_with_fallback(
    sqlite_conn: Any,
    target_table: str,
    common_cols: list[str],
    rows: list[dict[str, Any]],
    logger: logging.Logger,
) -> tuple[int, int]:
    """批量写入失败时逐条回退，避免单条脏数据导致整批丢失。"""
    if not rows:
        return 0, 0

    try:
        inserted = insert_rows_ignore(sqlite_conn, target_table, common_cols, rows)
        return inserted, 0
    except Exception as exc:
        logger.warning("  批量写入失败，改为逐条回退: %s", exc)

    inserted = 0
    errors = 0
    for row in rows:
        try:
            insert_rows_ignore(sqlite_conn, target_table, common_cols, [row])
            inserted += 1
        except Exception as exc:
            errors += 1
            logger.warning("  单条写入失败 uid=%s: %s", _extract_uid(row), exc)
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
    """通用同步：源 MySQL → 目标 SQLite（按 uid 去重）。

    从 MySQL ``source_table`` 分页读取全量行，
    若 ``uid`` 已存在于 SQLite ``target_table`` 则跳过，否则写入。
    """
    mysql_conn = connect_web_mysql(cfg)
    try:
        source_cols = load_mysql_columns(mysql_conn, source_table)
        if not source_cols:
            logger.error("  源表 %s 无列，跳过", source_table)
            return _empty_result()

        if UID_COLUMN not in source_cols:
            logger.error("  源表 %s 缺少 uid 列", source_table)
            return {"processed": 0, "inserted": 0, "skipped": 0, "error": 1}

        sqlite_conn = open_sqlite(target_db_path, cfg.busy_timeout_ms, cfg.use_wal_mode)
        try:
            target_cols = load_sqlite_columns(sqlite_conn, target_table)
        finally:
            sqlite_conn.close()

        common_cols = build_common_columns_ordered(target_cols, source_cols)
        if UID_COLUMN not in common_cols:
            logger.error("  目标表 %s 缺少 uid 列或与源表无公共列", target_table)
            return {"processed": 0, "inserted": 0, "skipped": 0, "error": 1}

        col_list = ", ".join(common_cols)

        extra_cols = [c for c in (skip_if_columns or []) if c in common_cols]
        if skip_if_columns and not extra_cols:
            logger.warning(
                "  skip_if_columns 中的列不在公共列中，将忽略: %s",
                skip_if_columns,
            )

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

                sqlite_conn = open_sqlite(target_db_path, cfg.busy_timeout_ms, cfg.use_wal_mode)
                try:
                    uid_values = [_extract_uid(r) for r in batch]
                    existing = fetch_existing_column_values(
                        sqlite_conn,
                        target_table,
                        UID_COLUMN,
                        uid_values,
                    )

                    to_insert: list[dict[str, Any]] = []
                    for r in batch:
                        uid = _extract_uid(r)
                        if not uid or uid in existing:
                            continue
                        to_insert.append(r)

                    skipped_in_batch = len(batch) - len(to_insert)
                finally:
                    sqlite_conn.close()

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
    """统计 MySQL 表总行数。"""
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
    """统计源 MySQL 表总行数（表不存在时返回 0）。"""
    conn = connect_web_mysql(cfg)
    try:
        return count_table_rows(conn, source_table)
    except Exception as exc:
        logger.warning("  统计失败（表可能未创建）: %s, err=%s", source_table, exc)
        return 0
    finally:
        conn.close()
