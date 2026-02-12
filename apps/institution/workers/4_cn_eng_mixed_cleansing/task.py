"""中英混合名称清洗任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。
处理逻辑：
- 从 trials_institution_names 读取 category=cn_eng_mixed 的记录
- 调用 pick_primary_entity 提取主实体名称作为 clean_name
- 若 clean_name 有变化则回写数据库
"""

import logging
import threading
from typing import Dict, Optional

from common.database import DatabaseConfig, SQLiteClient
from common.tqdm import create_tqdm
from database.names.trials_institution_cn_eng_mixed_names import (
    fetch_cn_eng_mixed_names_range,
)
from database.trials_institution_names import update_name_clean_name
from utils.config import CleansingConfig
from utils.name_cn_eng_mixed import clean_cn_eng_mixed_name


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

    每条记录的处理步骤：
    1. 读取 clean_name，为空或 is_manual=1 则跳过
    2. 调用 clean_cn_eng_mixed_name 清洗名称
    3. 若 clean_name 有变化，回写数据库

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
            try:
                record_id: int = row["id"]

                # ── 第1步：读取 clean_name，为空或 is_manual=1 则跳过 ──
                is_manual = row.get("is_manual", 0)
                old_clean_name = str(row.get("clean_name") or "")
                if not old_clean_name.strip() or is_manual == 1:
                    stats["skipped"] += 1
                    stats["processed"] += 1
                    with _lock:
                        pbar.update(1)
                    continue

                # ── 第2步：调用 clean_cn_eng_mixed_name 清洗名称 ──
                new_clean_name = clean_cn_eng_mixed_name(old_clean_name)

                # ── 第3步：若 clean_name 有变化，回写数据库 ──
                if new_clean_name != old_clean_name:
                    update_name_clean_name(db_client, record_id, new_clean_name)
                    stats["updated"] += 1
                else:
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
