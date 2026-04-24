"""中文研究者名称匹配 task：按区间匹配标准研究者并回写 is_manual。"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Set, Tuple

from common.database import DatabaseConfig, SQLiteClient
from database.trials_investigator_names import (
    fetch_trials_investigator_names_for_cn_match_range,
    update_trials_investigator_name_is_manual_by_id,
)
from utils.types import WorkerConfig


def _build_cn_match_pair_index(
    standard_rows: list[Dict[str, Any]],
) -> Set[Tuple[str, str]]:
    """构建标准研究者匹配键集合：(clean_name, institution_clean_name)。"""
    pairs: Set[Tuple[str, str]] = set()
    for row in standard_rows or []:
        clean_name = str(row.get("clean_name") or "").strip()
        institution_clean_name = str(row.get("institution_clean_name") or "").strip()
        if not clean_name or not institution_clean_name:
            continue
        pairs.add((clean_name, institution_clean_name))
    return pairs


def task(
    *,
    worker_config: WorkerConfig,
    start: int,
    end: int,
    standard_rows: list[Dict[str, Any]],
    logger: logging.Logger,
    pbar: Optional[Any] = None,
) -> Dict[str, int]:
    """按区间匹配并更新 is_manual=1。

    Args:
        worker_config: worker 配置。
        start: 区间起始下标（含）。
        end: 区间结束下标（含）。
        standard_rows: 标准研究者全量数据。
        logger: 日志器。
        pbar: 可选进度条。

    Returns:
        含 total、updated、skipped、error 的统计字典。
    """
    # region 步骤1: 初始化连接与匹配索引

    db_cfg = DatabaseConfig(
        database_path=worker_config.database_path,
        create_if_not_exists=worker_config.create_if_not_exists,
        use_wal_mode=worker_config.use_wal_mode,
        busy_timeout_ms=worker_config.busy_timeout_ms,
        db_max_retries=worker_config.db_max_retries,
        db_retry_delay=worker_config.db_retry_delay,
    )
    db = SQLiteClient(worker_config.database_path, db_cfg)
    pair_index = _build_cn_match_pair_index(standard_rows)
    total = 0
    updated = 0
    skipped = 0
    error = 0

    # endregion

    # region 步骤2: 分页读取区间并按二元键匹配

    try:
        limit = max(0, end - start + 1)
        rows = fetch_trials_investigator_names_for_cn_match_range(
            db,
            offset=start,
            limit=limit,
        )
        for row in rows or []:
            total += 1
            if pbar is not None:
                pbar.update(1)

            raw_id = row.get("id")
            if raw_id is None:
                skipped += 1
                continue
            try:
                row_id = int(raw_id)
            except (TypeError, ValueError):
                error += 1
                continue

            if int(row.get("is_manual") or 0) == 1:
                skipped += 1
                continue

            clean_name = str(row.get("clean_name") or "").strip()
            institution_clean_name = str(row.get("institution_clean_name") or "").strip()
            if not clean_name or not institution_clean_name:
                skipped += 1
                continue
            if (clean_name, institution_clean_name) not in pair_index:
                skipped += 1
                continue

            ok = update_trials_investigator_name_is_manual_by_id(
                db,
                row_id=row_id,
                is_manual=1,
            )
            if ok:
                updated += 1
            else:
                skipped += 1
    except Exception:  # noqa: BLE001
        logger.error("  中文名称匹配 task 区间[%d-%d] 执行异常", start, end, exc_info=True)
        error += 1
    finally:
        db.close()

    # endregion

    return {"total": total, "updated": updated, "skipped": skipped, "error": error}
