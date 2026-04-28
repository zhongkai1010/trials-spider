"""syn_chictr task：从 ChiCTR SQLite 迁移到 Web MySQL。"""

from __future__ import annotations

import logging
from typing import Dict

from common.tqdm import create_tqdm
from utils.mysql import build_common_columns, connect_web_mysql, insert_rows_ignore, load_columns as load_mysql_columns
from utils.sqlite import fetch_pending_rows, load_columns as load_sqlite_columns, mark_is_sync_batch, open_sqlite
from utils.types import SynCHICTRWorkerConfig

CHUNK_SIZE = 1000


def _empty_result() -> Dict[str, int]:
    return {"processed": 0, "inserted": 0, "skipped": 0, "error": 0}


def _sync_one_table(
    pending: int,
    source_table: str,
    target_table: str,
    cfg: SynCHICTRWorkerConfig,
    logger: logging.Logger,
    pbar_desc: str,
) -> Dict[str, int]:
    """通用同步：源 SQLite（ctr）→ 目标 MySQL（web）。"""
    if pending <= 0:
        return _empty_result()

    stats = _empty_result()

    # region 步骤1: 初始化连接
    src_conn = open_sqlite(cfg.ctr_database_path, cfg.busy_timeout_ms, cfg.use_wal_mode)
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
        logger.error("  同步表失败(%s -> %s): %s", source_table, target_table, exc, exc_info=True)
        stats["error"] += 1
    finally:
        # region 步骤4: 关闭连接
        mysql_conn.close()
        src_conn.close()
        # endregion

    return stats


def task_ctr_trials(pending: int, cfg: SynCHICTRWorkerConfig, logger: logging.Logger, pbar_desc: str) -> Dict[str, int]:
    """步骤2：同步 ``ctr_trials`` -> MySQL ``ctr_trial``。"""
    logger.debug("  [步骤2] 待处理行数=%d", pending)
    return _sync_one_table(pending, "ctr_trials", "ctr_trial", cfg, logger, pbar_desc)


def task_ctr_trials_details(
    pending: int, cfg: SynCHICTRWorkerConfig, logger: logging.Logger, pbar_desc: str
) -> Dict[str, int]:
    """步骤3：同步 ``ctr_trials_details`` -> MySQL ``ctr_trial_detail``。"""
    logger.debug("  [步骤3] 待处理行数=%d", pending)
    return _sync_one_table(pending, "ctr_trials_details", "ctr_trial_detail", cfg, logger, pbar_desc)


def task_ctr_trials_institutions(
    pending: int, cfg: SynCHICTRWorkerConfig, logger: logging.Logger, pbar_desc: str
) -> Dict[str, int]:
    """步骤4：同步 ``ctr_trials_institutions`` -> MySQL ``ctr_trial_institution``。"""
    logger.debug("  [步骤4] 待处理行数=%d", pending)
    return _sync_one_table(pending, "ctr_trials_institutions", "ctr_trial_institution", cfg, logger, pbar_desc)


def task_ctr_trials_investigators(
    pending: int, cfg: SynCHICTRWorkerConfig, logger: logging.Logger, pbar_desc: str
) -> Dict[str, int]:
    """步骤5：同步 ``ctr_trials_investigators`` -> MySQL ``ctr_trial_investigator``。"""
    logger.debug("  [步骤5] 待处理行数=%d", pending)
    return _sync_one_table(pending, "ctr_trials_investigators", "ctr_trial_investigator", cfg, logger, pbar_desc)


def task_ctr_trials_change_details(
    pending: int, cfg: SynCHICTRWorkerConfig, logger: logging.Logger, pbar_desc: str
) -> Dict[str, int]:
    """步骤6：同步 ``ctr_trials_change_details`` -> MySQL ``ctr_trial_change_detail``。"""
    logger.debug("  [步骤6] 待处理行数=%d", pending)
    return _sync_one_table(pending, "ctr_trials_change_details", "ctr_trial_change_detail", cfg, logger, pbar_desc)


def task_ctr_trials_changes(
    pending: int, cfg: SynCHICTRWorkerConfig, logger: logging.Logger, pbar_desc: str
) -> Dict[str, int]:
    """步骤7：同步 ``ctr_trials_changes`` -> MySQL ``ctr_trial_change``。"""
    logger.debug("  [步骤7] 待处理行数=%d", pending)
    return _sync_one_table(pending, "ctr_trials_changes", "ctr_trial_change", cfg, logger, pbar_desc)

