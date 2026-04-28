"""syn_trials task：单批处理各表同步逻辑（由 run 传入待处理行数）。"""

from __future__ import annotations

import logging
from typing import Dict

from common.tqdm import create_tqdm
from utils.mysql import (
    build_common_columns,
    connect_web_mysql,
    insert_rows_ignore,
    load_columns as load_mysql_columns,
)
from utils.sqlite import (
    fetch_pending_rows,
    load_columns as load_sqlite_columns,
    mark_is_sync_batch,
    open_sqlite,
)
from utils.types import SynTrialsWorkerConfig

CHUNK_SIZE = 1000


def _empty_result() -> Dict[str, int]:
    return {"processed": 0, "inserted": 0, "skipped": 0, "error": 0}


def task_trials_standard_institutions(
    pending: int,
    cfg: SynTrialsWorkerConfig,
    logger: logging.Logger,
    pbar_desc: str,
) -> Dict[str, int]:
    """步骤2：同步 ``trials_standard_institutions`` -> MySQL ``trials_standard_institution``。

    Args:
        pending: 本表 ``is_sync=0`` 行数（与 run 中统计一致）；为 0 时不访问库。
        cfg: syn_trials worker 配置。
        logger: 日志记录器。
        pbar_desc: 进度条左侧描述（由 run 传入）。
    """
    logger.debug("  [步骤2] 待处理行数=%d", pending)
    if pending <= 0:
        return _empty_result()

    # region 步骤1: 初始化参数与连接
    source_table = "trials_standard_institutions"
    target_table = "trials_standard_institution"
    stats = _empty_result()

    src_conn = open_sqlite(cfg.trials_database_path, cfg.busy_timeout_ms, cfg.use_wal_mode)
    mysql_conn = connect_web_mysql(cfg)
    # endregion
    try:
        # region 步骤2: 计算公共列（按目标表列顺序）
        target_cols = load_mysql_columns(mysql_conn, target_table)
        source_cols = load_sqlite_columns(src_conn, source_table)
        common_cols = build_common_columns(target_cols, source_cols)
        if not common_cols or "id" not in common_cols:
            stats["error"] += 1
            return stats
        # endregion

        # region 步骤3: 分批拉取 is_sync=0 → 批量写入目标 → 批量标记源端 is_sync
        col_list = ", ".join(common_cols)
        with create_tqdm(total=pending, desc=pbar_desc, unit="条", ncols=120, leave=True, position=0) as pbar:
            processed = 0
            while True:
                rows = fetch_pending_rows(src_conn, source_table, col_list, 0, CHUNK_SIZE)
                if not rows:
                    break

                batch = [dict(r) for r in rows]
                batch_ids = [r.get("id") for r in batch if r.get("id") is not None]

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
                processed += len(batch)
                pbar.update(len(batch))
        # endregion
    except Exception as exc:
        logger.error("  [步骤2] 执行失败: %s", exc, exc_info=True)
        stats["error"] += 1
    finally:
        # region 步骤4: 关闭连接
        mysql_conn.close()
        src_conn.close()
        # endregion
    return stats


def task_trials_institution_names(
    pending: int,
    cfg: SynTrialsWorkerConfig,
    logger: logging.Logger,
    pbar_desc: str,
) -> Dict[str, int]:
    """步骤3：同步 ``trials_institution_names`` -> MySQL ``trials_institution_name``。

    Args:
        pending: 本表 ``is_sync=0`` 行数。
        cfg: syn_trials worker 配置。
        logger: 日志记录器。
        pbar_desc: 进度条左侧描述（由 run 传入）。
    """
    logger.debug("  [步骤3] 待处理行数=%d", pending)
    if pending <= 0:
        return _empty_result()

    # region 步骤1: 初始化参数与连接
    source_table = "trials_institution_names"
    target_table = "trials_institution_name"
    stats = _empty_result()

    src_conn = open_sqlite(cfg.trials_database_path, cfg.busy_timeout_ms, cfg.use_wal_mode)
    mysql_conn = connect_web_mysql(cfg)
    # endregion
    try:
        # region 步骤2: 计算公共列（按目标表列顺序）
        target_cols = load_mysql_columns(mysql_conn, target_table)
        source_cols = load_sqlite_columns(src_conn, source_table)
        common_cols = build_common_columns(target_cols, source_cols)
        if not common_cols or "id" not in common_cols:
            stats["error"] += 1
            return stats
        # endregion

        # region 步骤3: 分批拉取 is_sync=0 → 批量写入目标 → 批量标记源端 is_sync
        col_list = ", ".join(common_cols)
        with create_tqdm(total=pending, desc=pbar_desc, unit="条", ncols=120, leave=True, position=0) as pbar:
            while True:
                rows = fetch_pending_rows(src_conn, source_table, col_list, 0, CHUNK_SIZE)
                if not rows:
                    break

                batch = [dict(r) for r in rows]
                batch_ids = [r.get("id") for r in batch if r.get("id") is not None]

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
        # endregion
    except Exception as exc:
        logger.error("  [步骤3] 执行失败: %s", exc, exc_info=True)
        stats["error"] += 1
    finally:
        # region 步骤4: 关闭连接
        mysql_conn.close()
        src_conn.close()
        # endregion
    return stats


def task_trials_institution_similarity(
    pending: int,
    cfg: SynTrialsWorkerConfig,
    logger: logging.Logger,
    pbar_desc: str,
) -> Dict[str, int]:
    """步骤4：同步 ``trials_institution_similarity`` -> MySQL 同名表。

    Args:
        pending: 本表 ``is_sync=0`` 行数。
        cfg: syn_trials worker 配置。
        logger: 日志记录器。
        pbar_desc: 进度条左侧描述（由 run 传入）。
    """
    logger.debug("  [步骤4] 待处理行数=%d", pending)
    if pending <= 0:
        return _empty_result()

    # region 步骤1: 初始化参数与连接
    source_table = "trials_institution_similarity"
    target_table = "trials_institution_similarity"
    stats = _empty_result()

    src_conn = open_sqlite(cfg.trials_database_path, cfg.busy_timeout_ms, cfg.use_wal_mode)
    mysql_conn = connect_web_mysql(cfg)
    # endregion
    try:
        # region 步骤2: 计算公共列（按目标表列顺序）
        target_cols = load_mysql_columns(mysql_conn, target_table)
        source_cols = load_sqlite_columns(src_conn, source_table)
        common_cols = build_common_columns(target_cols, source_cols)
        if not common_cols or "id" not in common_cols:
            stats["error"] += 1
            return stats
        # endregion

        # region 步骤3: 分批拉取 is_sync=0 → 批量写入目标 → 批量标记源端 is_sync
        col_list = ", ".join(common_cols)
        with create_tqdm(total=pending, desc=pbar_desc, unit="条", ncols=120, leave=True, position=0) as pbar:
            while True:
                rows = fetch_pending_rows(src_conn, source_table, col_list, 0, CHUNK_SIZE)
                if not rows:
                    break

                batch = [dict(r) for r in rows]
                batch_ids = [r.get("id") for r in batch if r.get("id") is not None]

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
        # endregion
    except Exception as exc:
        logger.error("  [步骤4] 执行失败: %s", exc, exc_info=True)
        stats["error"] += 1
    finally:
        # region 步骤4: 关闭连接
        mysql_conn.close()
        src_conn.close()
        # endregion
    return stats


def task_trials_standard_investigators(
    pending: int,
    cfg: SynTrialsWorkerConfig,
    logger: logging.Logger,
    pbar_desc: str,
) -> Dict[str, int]:
    """步骤5：同步 ``trials_standard_investigators`` -> Web MySQL ``trials_standard_investigator``。

    Args:
        pending: 本表 ``is_sync=0`` 行数。
        cfg: syn_trials worker 配置。
        logger: 日志记录器。
        pbar_desc: 进度条左侧描述（由 run 传入）。
    """
    logger.debug("  [步骤5] 待处理行数=%d", pending)
    if pending <= 0:
        return _empty_result()

    # region 步骤1: 初始化参数与连接
    source_table = "trials_standard_investigators"
    target_table = "trials_standard_investigator"
    stats = _empty_result()
    src_conn = open_sqlite(cfg.trials_database_path, cfg.busy_timeout_ms, cfg.use_wal_mode)
    mysql_conn = connect_web_mysql(cfg)
    # endregion
    try:
        # region 步骤2: 计算公共列（按目标表列顺序）
        target_cols = load_mysql_columns(mysql_conn, target_table)
        source_cols = load_sqlite_columns(src_conn, source_table)
        common_cols = build_common_columns(target_cols, source_cols)
        if not common_cols or "id" not in common_cols:
            stats["error"] += 1
            return stats
        # endregion

        # region 步骤3: 分批拉取 is_sync=0 → 批量写入目标 → 批量标记源端 is_sync
        col_list = ", ".join(common_cols)
        with create_tqdm(total=pending, desc=pbar_desc, unit="条", ncols=120, leave=True, position=0) as pbar:
            while True:
                rows = fetch_pending_rows(src_conn, source_table, col_list, 0, CHUNK_SIZE)
                if not rows:
                    break

                batch = [dict(r) for r in rows]
                batch_ids = [r.get("id") for r in batch if r.get("id") is not None]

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
        # endregion
    except Exception as exc:
        logger.error("  [步骤5] 执行失败: %s", exc, exc_info=True)
        stats["error"] += 1
    finally:
        # region 步骤6: 关闭连接
        mysql_conn.close()
        src_conn.close()
        # endregion
    return stats


def task_trials_investigator_names(
    pending: int,
    cfg: SynTrialsWorkerConfig,
    logger: logging.Logger,
    pbar_desc: str,
) -> Dict[str, int]:
    """步骤6：同步 ``trials_investigator_names`` -> Web MySQL ``trials_investigator_name``。

    Args:
        pending: 本表 ``is_sync=0`` 行数。
        cfg: syn_trials worker 配置。
        logger: 日志记录器。
        pbar_desc: 进度条左侧描述（由 run 传入）。
    """
    logger.debug("  [步骤6] 待处理行数=%d", pending)
    if pending <= 0:
        return _empty_result()

    # region 步骤1: 初始化参数与连接
    source_table = "trials_investigator_names"
    target_table = "trials_investigator_name"
    stats = _empty_result()
    src_conn = open_sqlite(cfg.trials_database_path, cfg.busy_timeout_ms, cfg.use_wal_mode)
    mysql_conn = connect_web_mysql(cfg)
    # endregion
    try:
        # region 步骤2: 计算公共列（按目标表列顺序）
        target_cols = load_mysql_columns(mysql_conn, target_table)
        source_cols = load_sqlite_columns(src_conn, source_table)
        common_cols = build_common_columns(target_cols, source_cols)
        if not common_cols or "id" not in common_cols:
            stats["error"] += 1
            return stats
        # endregion

        # region 步骤3: 分批拉取 is_sync=0 → 批量写入目标 → 批量标记源端 is_sync
        col_list = ", ".join(common_cols)
        with create_tqdm(total=pending, desc=pbar_desc, unit="条", ncols=120, leave=True, position=0) as pbar:
            while True:
                rows = fetch_pending_rows(src_conn, source_table, col_list, 0, CHUNK_SIZE)
                if not rows:
                    break

                batch = [dict(r) for r in rows]
                batch_ids = [r.get("id") for r in batch if r.get("id") is not None]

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
        # endregion
    except Exception as exc:
        logger.error("  [步骤6] 执行失败: %s", exc, exc_info=True)
        stats["error"] += 1
    finally:
        # region 步骤6: 关闭连接
        mysql_conn.close()
        src_conn.close()
        # endregion
    return stats
