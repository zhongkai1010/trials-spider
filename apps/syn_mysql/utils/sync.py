"""syn_mysql 共享同步函数：SQLite → MySQL 批量同步。"""

from __future__ import annotations

from typing import Any

from common.log import Logger
from common.mysql import UID_COLUMN, build_common_columns_ordered
from common.tqdm import create_tqdm

from .mysql import (
    _safe_identifier,
    connect_web_mysql,
    fetch_existing_column_values,
    insert_rows_ignore,
    load_columns as load_mysql_columns,
    update_rows_by_uid,
)
from .sqlite import count_table_rows, fetch_rows, load_columns as load_sqlite_columns, open_sqlite

CHUNK_SIZE = 1000
# 按 uid 更新时保留 MySQL 侧主键与创建时间
UPSERT_UPDATE_EXCLUDE_COLUMNS: frozenset[str] = frozenset({"id", UID_COLUMN, "created_at"})


def _empty_result() -> dict[str, int]:
    """构造空的统计结果字典。

    Returns:
        含 processed/inserted/skipped/error 均为 0 的字典。
    """
    return {"processed": 0, "inserted": 0, "skipped": 0, "error": 0}


def _empty_upsert_result() -> dict[str, int]:
    """构造空的 upsert 统计结果字典。

    Returns:
        含 processed/inserted/updated/skipped/error 均为 0 的字典。
    """
    return {"processed": 0, "inserted": 0, "updated": 0, "skipped": 0, "error": 0}


def _extract_uid(row: dict[str, Any]) -> str:
    return str(row.get(UID_COLUMN) or "").strip()


def _insert_rows_with_fallback(
    mysql_conn: Any,
    target_table: str,
    col_list: str,
    common_cols: list[str],
    rows: list[dict[str, Any]],
    logger: Logger,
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
            logger.warning("  单条写入失败 uid={}: {}", _extract_uid(row), exc)
    return inserted, errors


def _update_rows_with_fallback(
    mysql_conn: Any,
    target_table: str,
    update_cols: list[str],
    rows: list[dict[str, Any]],
    logger: Logger,
) -> tuple[int, int]:
    """批量按 uid 更新失败时逐条回退，避免单条脏数据导致整批丢失。"""
    if not rows:
        return 0, 0

    try:
        mysql_conn.begin()
        cur = mysql_conn.cursor()
        try:
            updated = update_rows_by_uid(cur, target_table, update_cols, rows)
        finally:
            cur.close()
        mysql_conn.commit()
        return updated, 0
    except Exception as exc:
        mysql_conn.rollback()
        logger.warning("  批量更新失败，改为逐条回退: {}", exc)

    updated = 0
    errors = 0
    for row in rows:
        try:
            mysql_conn.begin()
            cur = mysql_conn.cursor()
            try:
                updated += update_rows_by_uid(cur, target_table, update_cols, [row])
            finally:
                cur.close()
            mysql_conn.commit()
        except Exception as exc:
            mysql_conn.rollback()
            errors += 1
            logger.warning("  单条更新失败 uid={}: {}", _extract_uid(row), exc)
    return updated, errors


def sync_one_table(
    cfg: Any,
    source_db_path: str,
    source_table: str,
    target_table: str,
    logger: Logger,
    pbar_desc: str,
    chunk_size: int = CHUNK_SIZE,
    skip_if_columns: list[str] | None = None,
) -> dict[str, int]:
    """通用同步：源 SQLite → 目标 MySQL（按 uid 去重）。

    从 ``source_db_path`` 的 ``source_table`` 分页读取全量行，
    若 ``uid`` 已存在于 MySQL ``target_table`` 则跳过，否则写入。
    """
    src_conn = open_sqlite(source_db_path, cfg.busy_timeout_ms, cfg.use_wal_mode)
    mysql_conn = connect_web_mysql(cfg)
    try:
        target_cols = load_mysql_columns(mysql_conn, target_table)
        source_cols = load_sqlite_columns(src_conn, source_table)
        if UID_COLUMN not in source_cols:
            logger.error("  源表 {} 缺少 uid 列", source_table)
            return {"processed": 0, "inserted": 0, "skipped": 0, "error": 1}

        common_cols = build_common_columns_ordered(target_cols, source_cols)
        if not common_cols or UID_COLUMN not in common_cols:
            logger.error(
                "  公共列为空或缺少 uid 列: {} -> {}",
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
        # 一次性加载目标表中所有已存在的 uid，避免逐批查询
        existing_uids: set[str] = set()
        with mysql_conn.cursor() as mcur:
            safe_uid = _safe_identifier(UID_COLUMN, "列名")
            safe_target = _safe_identifier(target_table, "表名")
            mcur.execute(f"SELECT {safe_uid} FROM {safe_target}")
            for row in mcur.fetchall():
                val = row.get(UID_COLUMN) if isinstance(row, dict) else row[0]
                if val:
                    existing_uids.add(str(val))

        last_id = 0

        with create_tqdm(total=total_rows, desc=pbar_desc, unit="条", ncols=120, leave=False, position=0) as pbar:
            while True:
                rows = fetch_rows(src_conn, source_table, col_list, last_id, chunk_size)
                if not rows:
                    break

                batch = [dict(r) for r in rows]
                last_id = max(int(r["id"]) for r in rows)

                try:
                    mcur = mysql_conn.cursor()
                    try:
                        extra_existing: dict[str, set[str]] = {}
                        for col in extra_cols:
                            col_vals = [str(r.get(col) or "").strip() for r in batch]
                            extra_existing[col] = fetch_existing_column_values(
                                mcur,
                                target_table,
                                col,
                                col_vals,
                            )

                        to_insert: list[dict[str, Any]] = []
                        for r in batch:
                            uid = _extract_uid(r)
                            if not uid or uid in existing_uids:
                                continue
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


def sync_one_table_upsert(
    cfg: Any,
    source_db_path: str,
    source_table: str,
    target_table: str,
    logger: Logger,
    pbar_desc: str,
    chunk_size: int = CHUNK_SIZE,
) -> dict[str, int]:
    """按 uid upsert 同步：MySQL 已有 uid 则更新，否则插入。

    从 ``source_db_path`` 的 ``source_table`` 分页读取全量行，
    按 ``uid`` 匹配 MySQL ``target_table``：存在则更新业务字段，不存在则插入。
    更新时保留 MySQL 侧 ``id``、``uid``、``created_at``。
    """
    src_conn = open_sqlite(source_db_path, cfg.busy_timeout_ms, cfg.use_wal_mode)
    mysql_conn = connect_web_mysql(cfg)
    try:
        target_cols = load_mysql_columns(mysql_conn, target_table)
        source_cols = load_sqlite_columns(src_conn, source_table)
        if UID_COLUMN not in source_cols:
            logger.error("  源表 {} 缺少 uid 列", source_table)
            return {"processed": 0, "inserted": 0, "updated": 0, "skipped": 0, "error": 1}

        common_cols = build_common_columns_ordered(target_cols, source_cols)
        if not common_cols or UID_COLUMN not in common_cols:
            logger.error(
                "  公共列为空或缺少 uid 列: {} -> {}",
                source_table,
                target_table,
            )
            return {"processed": 0, "inserted": 0, "updated": 0, "skipped": 0, "error": 1}

        update_cols = [col for col in common_cols if col not in UPSERT_UPDATE_EXCLUDE_COLUMNS]
        if not update_cols:
            logger.error("  无可更新列: {} -> {}", source_table, target_table)
            return {"processed": 0, "inserted": 0, "updated": 0, "skipped": 0, "error": 1}

        col_list = ", ".join(common_cols)
        stats = _empty_upsert_result()
        total_rows = count_table_rows(src_conn, source_table)
        # 一次性加载目标表中所有已存在的 uid，避免逐批查询
        existing_uids: set[str] = set()
        with mysql_conn.cursor() as mcur:
            safe_uid = _safe_identifier(UID_COLUMN, "列名")
            safe_target = _safe_identifier(target_table, "表名")
            mcur.execute(f"SELECT {safe_uid} FROM {safe_target}")
            for row in mcur.fetchall():
                val = row.get(UID_COLUMN) if isinstance(row, dict) else row[0]
                if val:
                    existing_uids.add(str(val))

        last_id = 0

        with create_tqdm(total=total_rows, desc=pbar_desc, unit="条", ncols=120, leave=False, position=0) as pbar:
            while True:
                rows = fetch_rows(src_conn, source_table, col_list, last_id, chunk_size)
                if not rows:
                    break

                batch = [dict(r) for r in rows]
                last_id = max(int(r["id"]) for r in rows)

                to_insert: list[dict[str, Any]] = []
                to_update: list[dict[str, Any]] = []
                skipped_in_batch = 0
                for row in batch:
                    uid = _extract_uid(row)
                    if not uid:  # 无 uid 无法匹配，跳过
                        skipped_in_batch += 1
                        continue
                    if uid in existing_uids:
                        to_update.append(row)
                    else:
                        to_insert.append(row)

                inserted, insert_errors = _insert_rows_with_fallback(
                    mysql_conn,
                    target_table,
                    col_list,
                    common_cols,
                    to_insert,
                    logger,
                )
                updated, update_errors = _update_rows_with_fallback(
                    mysql_conn,
                    target_table,
                    update_cols,
                    to_update,
                    logger,
                )

                stats["processed"] += len(batch)
                stats["inserted"] += inserted
                stats["updated"] += updated
                stats["skipped"] += skipped_in_batch
                stats["error"] += insert_errors + update_errors
                pbar.update(len(batch))

        return stats
    except Exception as exc:
        logger.exception("  upsert 同步表失败({} -> {}): {}", source_table, target_table, exc)
        return {"processed": 0, "inserted": 0, "updated": 0, "skipped": 0, "error": 1}
    finally:
        mysql_conn.close()
        src_conn.close()


def count_source_rows(db_path: str, table_name: str, cfg: Any, logger: Logger) -> int:
    """统计源 SQLite 表总行数（表不存在时返回 0）。"""
    conn = open_sqlite(db_path, cfg.busy_timeout_ms, False)
    try:
        return count_table_rows(conn, table_name)
    except Exception as exc:  # noqa: BLE001
        logger.warning("  统计失败（表可能未创建）: {}, err={}", table_name, exc)
        return 0
    finally:
        conn.close()
