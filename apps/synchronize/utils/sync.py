"""synchronize 共享同步函数：SQLite → MySQL 批量同步。"""

from __future__ import annotations

import logging
from typing import Any, Dict

from common.tqdm import create_tqdm

from .mysql import build_common_columns, connect_web_mysql, insert_rows_ignore, load_columns as load_mysql_columns
from .sqlite import fetch_pending_rows, load_columns as load_sqlite_columns, mark_is_sync_batch, open_sqlite

CHUNK_SIZE = 1000


def _empty_result() -> Dict[str, int]:
    return {"processed": 0, "inserted": 0, "skipped": 0, "error": 0}


def sync_one_table(
    cfg: Any,
    source_db_path: str,
    source_table: str,
    target_table: str,
    logger: logging.Logger,
    pbar_desc: str,
    chunk_size: int = CHUNK_SIZE,
) -> Dict[str, int]:
    """通用同步：源 SQLite → 目标 MySQL。

    从 ``source_db_path`` 的 ``source_table`` 中读取 ``is_sync=0`` 行，
    按公共列顺序写入 MySQL 的 ``target_table``，成功后标记 ``is_sync=1``。

    Args:
        cfg: worker 配置对象（须包含 web_db_* 字段和 busy_timeout_ms/use_wal_mode）。
        source_db_path: 源 SQLite 数据库路径。
        source_table: 源表名。
        target_table: 目标 MySQL 表名。
        logger: 日志记录器。
        pbar_desc: 进度条描述文本。

    Returns:
        {"processed": int, "inserted": int, "skipped": int, "error": int}
    """
    src_conn = open_sqlite(source_db_path, cfg.busy_timeout_ms, cfg.use_wal_mode)
    mysql_conn = connect_web_mysql(cfg)
    try:
        target_cols = load_mysql_columns(mysql_conn, target_table)
        source_cols = load_sqlite_columns(src_conn, source_table)
        common_cols = build_common_columns(target_cols, source_cols)
        if not common_cols or "id" not in common_cols:
            logger.error("  公共列为空或缺少 id 列: %s -> %s", source_table, target_table)
            return {"processed": 0, "inserted": 0, "skipped": 0, "error": 1}

        col_list = ", ".join(common_cols)
        stats = _empty_result()
        with create_tqdm(total=0, desc=pbar_desc, unit="条", ncols=120, leave=False, position=0) as pbar:
            is_first = True
            while True:
                rows = fetch_pending_rows(src_conn, source_table, col_list, 0, chunk_size)
                if not rows:
                    break

                batch = [dict(r) for r in rows]
                batch_ids = [r.get("id") for r in batch if r.get("id") is not None]

                if is_first:
                    pbar.total = _count_pending(src_conn, source_table)
                    pbar.refresh()
                    is_first = False

                mysql_conn.begin()
                src_conn.execute("BEGIN")
                try:
                    mcur = mysql_conn.cursor()
                    try:
                        inserted = insert_rows_ignore(mcur, target_table, col_list, common_cols, batch)
                    finally:
                        mcur.close()

                    mark_is_sync_batch(src_conn, source_table, batch_ids)
                    mysql_conn.commit()
                    src_conn.commit()
                except Exception:
                    mysql_conn.rollback()
                    src_conn.rollback()
                    raise

                stats["processed"] += len(batch)
                stats["inserted"] += inserted
                stats["skipped"] += max(0, len(batch) - inserted)
                pbar.update(len(batch))

        return stats
    except Exception as exc:
        logger.error("  同步表失败(%s -> %s): %s", source_table, target_table, exc, exc_info=True)
        return {"processed": 0, "inserted": 0, "skipped": 0, "error": 1}
    finally:
        mysql_conn.close()
        src_conn.close()


def _count_pending(src_conn: Any, table_name: str) -> int:
    row = src_conn.execute(f"SELECT COUNT(*) FROM {table_name} WHERE is_sync = 0").fetchone()
    return int(row[0]) if row else 0


def count_pending_rows(db_path: str, table_name: str, cfg: Any, logger: logging.Logger) -> int:
    """统计表中 ``is_sync=0`` 的总数（表不存在时返回 0）。"""
    conn = open_sqlite(db_path, cfg.busy_timeout_ms, False)
    try:
        row = conn.execute(f"SELECT COUNT(*) FROM {table_name} WHERE is_sync = 0").fetchone()
        return int(row[0]) if row else 0
    except Exception as exc:  # noqa: BLE001
        logger.warning("  统计失败（表可能未创建）: %s, err=%s", table_name, exc)
        return 0
    finally:
        conn.close()
