"""机构名称规范化 task：标准研究者表多线程同步 + trials_investigator_names 区间处理."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from common.database import DatabaseConfig, SQLiteClient
from database.trials_institution_names import find_trials_institution_payload_by_name
from database.trials_investigator_names import (
    fetch_trials_investigator_names_range,
    update_investigator_name_institution_by_id,
)
from utils.types import WorkerConfig


def task_institution(
    *,
    worker_config: WorkerConfig,
    start: int,
    end: int,
    logger: logging.Logger,
    pbar: Optional[Any] = None,
) -> Dict[str, int]:
    """处理 trials_investigator_names 指定 id 区间：institution_name 匹配 trials_institution_names.name 则同步。

    Args:
        worker_config: 含主库路径等配置。
        start: 任务区间内最小行下标（含）。
        end: 任务区间内最大行下标（含）。
        logger: 日志器。
        pbar: 可选 tqdm，每处理一行 update(1)。

    Returns:
        含 total、updated、skipped、error 的统计字典。
    """
    # region 步骤1: 初始化连接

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

    # region 步骤2: 按区间读取并匹配 trials_institution_names.name

    try:
        limit = max(0, end - start + 1)
        rows = fetch_trials_investigator_names_range(db, offset=start, limit=limit)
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
            inst = str(row.get("institution_name") or "").strip()
            if not inst:
                skipped += 1
                continue
            info = find_trials_institution_payload_by_name(db, name=inst)
            if not info:
                skipped += 1
                continue
            ok = update_investigator_name_institution_by_id(
                db,
                row_id=row_id,
                institution_clean_name=info.get("institution_clean_name"),
                country=info.get("country"),
                province=info.get("province"),
                city=info.get("city"),
                district=info.get("district"),
                address=info.get("address"),
            )
            if ok:
                updated += 1
            else:
                skipped += 1
    except Exception:  # noqa: BLE001
        logger.error("task_institution 区间[%d-%d] 执行异常", start, end, exc_info=True)
        error += 1
    finally:
        db.close()

    # endregion

    return {"total": total, "updated": updated, "skipped": skipped, "error": error}
