"""CN_PURE clean_name 后处理任务模块。

提供任务处理函数，供 run.py 按任务范围调用。
处理逻辑：
- 缺字修复：文本不含"学院"但含"院"时，在"院"前补"医"
- 按分隔符分割取首段并保留分隔符
- 将处理结果回写到 trials_institution_cn_pure_names
"""

import logging
import threading
from typing import Dict, List, Optional

from apps.institution.utils.config import CleansingConfig
from common.database import DatabaseConfig, SQLiteClient
from common.tqdm import create_tqdm
from database.trials_institution_cn_pure_names import (
    fetch_cn_pure_names_range,
    update_cn_pure_name_clean_name,
)
from utils.name_cn_pure import (
    DEFAULT_SEPARATORS,
    fix_missing_medical_char_before_yuan,
    process_clean_name_by_separators,
)


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CleansingConfig,
    logger: logging.Logger,
    *,
    position: int = 0,
    worker_name: str = "CN_PURE清理",
    separators: Optional[List[str]] = None,
    pbar_lock: Optional[threading.Lock] = None,
) -> Dict[str, int]:
    """处理指定区间的 CN_PURE 记录，清理 clean_name。

    处理流程（每行）：
    1. 读取 clean_name，为空或 is_manual=1 则跳过
    2. 缺字修复 + 按分隔符处理
    3. 若 clean_name 有变化，回写数据库
    """
    if separators is None:
        separators = DEFAULT_SEPARATORS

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
        rows = fetch_cn_pure_names_range(db_client, start_idx, total)

        for row in rows:
            try:
                record_id_raw = row.get("id")
                if record_id_raw is None:
                    raise ValueError("记录缺少 id 字段")
                record_id = int(record_id_raw)

                # ── 第1步：读取 clean_name，为空或 is_manual=1 则跳过 ──
                is_manual = row.get("is_manual", 0)
                old_clean_name = str(row.get("clean_name") or "")
                if not old_clean_name.strip() or is_manual == 1:
                    stats["skipped"] += 1
                    stats["processed"] += 1
                    with _lock:
                        pbar.update(1)
                    continue

                # ── 第2步：缺字修复 + 按分隔符处理 ──
                new_clean_name = fix_missing_medical_char_before_yuan(old_clean_name)
                new_clean_name = process_clean_name_by_separators(new_clean_name, separators)

                # ── 第3步：若 clean_name 有变化，回写数据库 ──
                if new_clean_name != old_clean_name:
                    update_cn_pure_name_clean_name(db_client, record_id, new_clean_name)
                    stats["updated"] += 1
                else:
                    stats["skipped"] += 1

                stats["processed"] += 1
            except Exception as e:
                stats["error"] += 1
                stats["processed"] += 1
                logger.error(
                    "CN_PURE clean_name 处理失败: id=%s, clean_name=%s, error=%s",
                    row.get("id"),
                    row.get("clean_name"),
                    e,
                    exc_info=True,
                )
            with _lock:
                pbar.update(1)
    except Exception as e:
        logger.error(
            "CN_PURE 子线程处理失败: start=%d end=%d, error=%s",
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
