"""CTR数据机构名称清理与映射任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。
"""

import logging
import threading
from typing import Any, Dict, Optional

from apps.institution.utils.config import CTRConfig
from common.database import DatabaseConfig, SQLiteClient
from database.ctr_trials_institutions import fetch_ctr_trials_institutions_range
from database.trials_institution_names import upsert_trials_institution_name
from utils.name import classify_name, normalize_name


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CTRConfig,
    logger: logging.Logger,
    *,
    pbar: Optional[Any] = None,
    pbar_lock: Optional[threading.Lock] = None,
) -> Dict[str, int]:
    """处理指定区间的CTR记录，提取机构名称并写入 trials_institution_names。

    Args:
        start_idx: 起始索引（包含）
        end_idx: 结束索引（包含）
        thread_id: 线程ID（用于日志）
        config: CTR配置对象
        logger: 日志对象
        pbar: 共享进度条实例
        pbar_lock: 进度条线程锁

    Returns:
        包含 inserted, skipped, error 的字典
    """

    _lock = pbar_lock if pbar_lock is not None else threading.Lock()
    stats = {"inserted": 0, "skipped": 0, "error": 0}

    read_db: SQLiteClient | None = None
    write_db: SQLiteClient | None = None
    try:
        db_cfg = DatabaseConfig(use_wal_mode=config.use_wal_mode, create_if_not_exists=False)
        read_db = SQLiteClient(config.ctr_db_path, db_cfg)
        write_db = SQLiteClient(config.database_path, db_cfg)
        rows = fetch_ctr_trials_institutions_range(read_db, start_idx, end_idx)

        for row in rows:
            registration_number = row.get("registration_number") or ""
            institution_name = row.get("institution_name") or ""
            if not institution_name.strip():
                stats["skipped"] += 1
                if pbar:
                    with _lock:
                        pbar.update(1)
                continue

            try:
                clean_name = normalize_name(institution_name)
                category = classify_name(institution_name)
                ok = upsert_trials_institution_name(
                    db=write_db,
                    name=institution_name,
                    clean_name=clean_name,
                    source="ctr_trials",
                    third_party_id=registration_number,
                    category=category,
                    country=row.get("country"),
                    province=row.get("province"),
                    city=row.get("city"),
                    district=row.get("district"),
                    address=row.get("address"),
                )
                if ok:
                    stats["inserted"] += 1
                else:
                    stats["skipped"] += 1
            except Exception as e:
                stats["error"] += 1
                logger.error(
                    "CTR 写入失败: registration_number=%s, name=%s, error=%s",
                    registration_number,
                    institution_name,
                    e,
                    exc_info=True,
                )
            if pbar:
                with _lock:
                    pbar.update(1)
    except Exception as e:
        logger.error(
            "CTR 子线程处理失败: start=%d end=%d, error=%s",
            start_idx,
            end_idx,
            e,
            exc_info=True,
        )
        stats["error"] += 1
    finally:
        if read_db is not None:
            read_db.close()
        if write_db is not None:
            write_db.close()
    return stats
