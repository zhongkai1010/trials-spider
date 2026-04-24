"""研究者名称分类 task：按区间重算 category 并回写。"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from common.database import DatabaseConfig, SQLiteClient
from database.trials_investigator_names import (
    fetch_trials_investigator_names_for_classify_range,
    update_trials_investigator_name_category_by_id,
)
from utils.name import classify_name
from utils.types import WorkerConfig


def task(
    *,
    worker_config: WorkerConfig,
    start: int,
    end: int,
    logger: logging.Logger,
    pbar: Optional[Any] = None,
) -> Dict[str, int]:
    """处理 trials_investigator_names 指定区间：基于 clean_name 重算 category 并更新。

    Args:
        worker_config: worker 配置。
        start: 区间起始下标（含）。
        end: 区间结束下标（含）。
        logger: 日志器。
        pbar: 可选进度条，每处理一行更新一次。

    Returns:
        含 total、updated、skipped、error 的统计字典。
    """
    # region 步骤1: 初始化数据库连接

    db_cfg = DatabaseConfig(
        database_path=worker_config.database_path,
        create_if_not_exists=worker_config.create_if_not_exists,
        use_wal_mode=worker_config.use_wal_mode,
        busy_timeout_ms=worker_config.busy_timeout_ms,
        db_max_retries=worker_config.db_max_retries,
        db_retry_delay=worker_config.db_retry_delay,
    )
    db = SQLiteClient(worker_config.database_path, db_cfg)
    total = 0
    updated = 0
    skipped = 0
    error = 0

    # endregion

    # region 步骤2: 读取区间并按 clean_name 重算 category

    try:
        limit = max(0, end - start + 1)
        rows = fetch_trials_investigator_names_for_classify_range(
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
            new_category = classify_name(clean_name)
            old_category = str(row.get("category") or "").strip()
            if new_category == old_category:
                skipped += 1
                continue

            ok = update_trials_investigator_name_category_by_id(
                db,
                row_id=row_id,
                category=new_category,
            )
            if ok:
                updated += 1
            else:
                skipped += 1
    except Exception:  # noqa: BLE001
        logger.error("  分类 task 区间[%d-%d] 执行异常", start, end, exc_info=True)
        error += 1
    finally:
        db.close()

    # endregion

    return {"total": total, "updated": updated, "skipped": skipped, "error": error}
