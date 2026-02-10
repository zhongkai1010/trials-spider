"""中英混合名称清洗任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。
处理逻辑：
- 从 trials_institution_names 读取 category=cn_eng_mixed 的记录
- 对中英混合名称进行清洗
- 将处理结果回写
"""

import logging
import threading
from typing import Any, Dict, Optional

from apps.institution.utils.config import CleansingConfig
from common.database import DatabaseConfig, SQLiteClient
from common.tqdm import create_tqdm
from database.trials_institution_cn_eng_mixed_names import fetch_cn_eng_mixed_names_range


def _process_cn_eng_mixed_row(
    logger: logging.Logger,
    db_client: SQLiteClient,
    row: Dict[str, Any],
) -> Dict[str, int]:
    """处理单行 cn_eng_mixed 数据，返回处理统计。"""
    stats = {"processed": 0, "updated": 0, "skipped": 0, "error": 0}
    try:
        # TODO: 实现具体的中英混合名称清洗逻辑
        stats["skipped"] += 1
        stats["processed"] += 1
    except Exception as e:
        stats["error"] += 1
        stats["processed"] += 1
        logger.error(
            "CN_ENG_MIXED 处理失败: id=%s, name=%s, error=%s",
            row.get("id"),
            row.get("name"),
            e,
            exc_info=True,
        )
    return stats


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CleansingConfig,
    logger: logging.Logger,
    *,
    position: int = 0,
    worker_name: str = "中英混合清洗",
    pbar_lock: Optional[threading.Lock] = None,
) -> Dict[str, int]:
    """处理指定区间的 cn_eng_mixed 记录。

    Args:
        start_idx: 起始索引（包含）
        end_idx: 结束索引（包含）
        thread_id: 线程ID（用于日志）
        config: 清理配置对象
        logger: 日志对象
        position: 进度条位置
        worker_name: 进度条名称
        pbar_lock: 进度条线程锁

    Returns:
        包含 processed, updated, skipped, error 的字典
    """
    _lock = pbar_lock if pbar_lock is not None else threading.Lock()
    db_client: SQLiteClient | None = None
    stats = {"processed": 0, "updated": 0, "skipped": 0, "error": 0}
    total = end_idx - start_idx + 1
    pbar = create_tqdm(
        total=total,
        desc=f"{worker_name}-线程{thread_id}[{start_idx + 1}-{end_idx + 1}]",
        unit="条",
        position=position,
        leave=True,
    )

    try:
        db_client = SQLiteClient(
            config.database_path,
            DatabaseConfig(use_wal_mode=config.use_wal_mode, create_if_not_exists=False),
        )
        rows = fetch_cn_eng_mixed_names_range(db_client, start_idx, total)

        for row in rows:
            row_stats = _process_cn_eng_mixed_row(logger, db_client, row)
            for key in stats:
                stats[key] += row_stats.get(key, 0)
            with _lock:
                pbar.update(1)
    except Exception as e:
        logger.error(
            "CN_ENG_MIXED 子线程处理失败: start=%d end=%d, error=%s",
            start_idx,
            end_idx,
            e,
            exc_info=True,
        )
        stats["error"] += 1
    finally:
        with _lock:
            pbar.close()
        if db_client is not None:
            db_client.close()
    return stats
