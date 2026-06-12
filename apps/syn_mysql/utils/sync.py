"""syn_mysql 共享同步函数：SQLite → MySQL 批量同步。"""

from __future__ import annotations

import logging
from typing import Any

from common.tqdm import create_tqdm

from .mysql import (
    build_common_columns,
    connect_web_mysql,
    fetch_existing_column_values,
    fetch_existing_sync_guids,
    insert_rows_ignore,
    load_columns as load_mysql_columns,
)
from .sqlite import count_table_rows, fetch_rows, load_columns as load_sqlite_columns, open_sqlite

CHUNK_SIZE = 1000


def _empty_result() -> dict[str, int]:
    return {"processed": 0, "inserted": 0, "skipped": 0, "error": 0}


def _insert_rows_with_fallback(
    mysql_conn: Any,
    target_table: str,
    col_list: str,
    common_cols: list[str],
    rows: list[dict[str, Any]],
    logger: logging.Logger,
) -> tuple[int, int]:
    """批量写入失败时逐条回退，避免单条脏数据导致整批丢失。"""
    if not rows:
        return 0, 0

    try:
        mysql_conn.begin()
        cur = mysql_conn.cursor()
        try:
            inserted = insert_rows_ignore(cur, target_table, col_list, common_cols, rows)
        finally:
            cur.close()
        mysql_conn.commit()
        return inserted, 0
    except Exception as exc:
        mysql_conn.rollback()
        logger.warning("  批量写入失败，改为逐条回退: {}", exc)

    inserted = 0
    errors = 0
    for row in rows:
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
                "  单条写入失败 sync_guid={}: {}",
                str(row.get("sync_guid") or "").strip(),
                exc,
            )
    return inserted, errors


def sync_one_table(
    cfg: Any,
    source_db_path: str,
    source_table: str,
    target_table: str,
    logger: logging.Logger,
    pbar_desc: str,
    chunk_size: int = CHUNK_SIZE,
    skip_if_columns: list[str] | None = None,
) -> dict[str, int]:
    """通用同步：源 SQLite → 目标 MySQL（按 sync_guid 去重）。

    从 ``source_db_path`` 的 ``source_table`` 分页读取全量行，
    若 ``sync_guid`` 已存在于 MySQL ``target_table`` 则跳过，否则写入。

    Args:
        cfg: worker 配置对象（须包含 web_db_* 字段和 busy_timeout_ms/use_wal_mode）。
        source_db_path: 源 SQLite 数据库路径。
        source_table: 源表名。
        target_table: 目标 MySQL 表名。
        logger: 日志记录器。
        pbar_desc: 进度条描述文本。
        chunk_size: 每批处理行数。
        skip_if_columns: 额外去重列名列表，若这些列的值已在目标表中存在则跳过该行。
            例如 trials_institution 需传入 ["name"]。

    Returns:
        {"processed": int, "inserted": int, "skipped": int, "error": int}
    """
    src_conn = open_sqlite(source_db_path, cfg.busy_timeout_ms, cfg.use_wal_mode)
    mysql_conn = connect_web_mysql(cfg)
    try:
        target_cols = load_mysql_columns(mysql_conn, target_table)
        source_cols = load_sqlite_columns(src_conn, source_table)
        common_cols = build_common_columns(target_cols, source_cols)
        if not common_cols or "sync_guid" not in common_cols:
            logger.error(
                "  公共列为空或缺少 sync_guid 列: {} -> {}",
                source_table,
                target_table,
            )
            return {"processed": 0, "inserted": 0, "skipped": 0, "error": 1}

        extra_cols = [c for c in (skip_if_columns or []) if c in common_cols]
        if skip_if_columns and not extra_cols:
            logger.warning(
                "  skip_if_columns 中指定的列不在公共列中，将忽略: {}",
                skip_if_columns,
            )

        col_list = ", ".join(common_cols)
        stats = _empty_result()
        total_rows = count_table_rows(src_conn, source_table)
        offset = 0

        with create_tqdm(total=total_rows, desc=pbar_desc, unit="条", ncols=120, leave=False, position=0) as pbar:
            while True:
                rows = fetch_rows(src_conn, source_table, col_list, offset, chunk_size)
                if not rows:
                    break

                batch = [dict(r) for r in rows]
                offset += len(batch)

                try:
                    mcur = mysql_conn.cursor()
                    try:
                        guids = [str(r.get("sync_guid") or "").strip() for r in batch]
                        existing = fetch_existing_sync_guids(mcur, target_table, guids)

                        # 额外去重列：检查这些列的值是否已存在于目标表中
                        extra_existing: dict[str, set[str]] = {}
                        for col in extra_cols:
                            col_vals = [str(r.get(col) or "").strip() for r in batch]
                            extra_existing[col] = fetch_existing_column_values(mcur, target_table, col, col_vals)

                        to_insert: list[dict[str, Any]] = []
                        for r in batch:
                            guid = str(r.get("sync_guid") or "").strip()
                            if not guid or guid in existing:
                                continue
                            # 检查额外去重列
                            extra_skip = False
                            for col in extra_cols:
                                val = str(r.get(col) or "").strip()
                                if val and val in extra_existing.get(col, set()):
                                    extra_skip = True
                                    break
                            if extra_skip:
                                continue
                            to_insert.append(r)

                        skipped_in_batch = len(batch) - len(to_insert)
                    finally:
                        mcur.close()
                except Exception:
                    mysql_conn.rollback()
                    raise

                inserted, errors = _insert_rows_with_fallback(
                    mysql_conn,
                    target_table,
                    col_list,
                    common_cols,
                    to_insert,
                    logger,
                )

                stats["processed"] += len(batch)
                stats["inserted"] += inserted
                stats["skipped"] += skipped_in_batch
                stats["error"] += errors
                pbar.update(len(batch))

        return stats
    except Exception as exc:
        logger.exception("  同步表失败({} -> {}): {}", source_table, target_table, exc)
        return {"processed": 0, "inserted": 0, "skipped": 0, "error": 1}
    finally:
        mysql_conn.close()
        src_conn.close()


def count_source_rows(db_path: str, table_name: str, cfg: Any, logger: logging.Logger) -> int:
    """统计源 SQLite 表总行数（表不存在时返回 0）。"""
    conn = open_sqlite(db_path, cfg.busy_timeout_ms, False)
    try:
        return count_table_rows(conn, table_name)
    except Exception as exc:  # noqa: BLE001
        logger.warning("  统计失败（表可能未创建）: {}, err={}", table_name, exc)
        return 0
    finally:
        conn.close()
