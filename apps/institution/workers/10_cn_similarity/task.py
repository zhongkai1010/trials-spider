"""中文相似度匹配任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。
处理逻辑：
- 从 trials_institution_names 读取 category=cn_pure 的记录
- 用 clean_name 在 trials_benchmark_institutions 中匹配（aliases、clean_name、name）
- 匹配成功则将 benchmark 的 clean_name 更新到 trials_institution_names，同时 is_manual=1
"""

import logging
import threading
from typing import Dict, Optional

from common.database import DatabaseConfig, SQLiteClient
from common.tqdm import create_tqdm
from database.trials_benchmark_institutions import find_matching_benchmark
from database.trials_institution_cn_pure_names import fetch_cn_pure_names_range
from database.trials_institution_names import update_name_clean_name_and_manual
from utils.config import CleansingConfig


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CleansingConfig,
    logger: logging.Logger,
    *,
    position: int = 0,
    worker_name: str = "中文相似度匹配",
    pbar_lock: Optional[threading.Lock] = None,
) -> Dict[str, int]:
    """处理指定区间的 cn_pure 记录，进行相似度匹配。

    每条记录的处理步骤：
    1. 读取 clean_name，为空则使用 name；is_manual=1 则跳过
    2. 用 clean_name 在 trials_benchmark_institutions 中匹配
       （依次查 clean_name、name、aliases 是否包含）
    3. 匹配成功则将 benchmark 的 clean_name 更新到当前记录，同时 is_manual=1

    Args:
        start_idx: 起始索引（包含）
        end_idx: 结束索引（包含）
        thread_id: 线程ID（用于日志）
        config: 配置对象
        logger: 日志对象
        position: 进度条位置
        worker_name: 进度条名称
        pbar_lock: 进度条线程锁

    Returns:
        包含 processed, matched, skipped, error 的字典
    """
    _lock = pbar_lock if pbar_lock is not None else threading.Lock()
    db_client: SQLiteClient | None = None
    stats = {"processed": 0, "matched": 0, "skipped": 0, "error": 0}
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
                record_id: int = row["id"]

                # ── 第1步：读取 clean_name，is_manual=1 则跳过 ──
                is_manual = row.get("is_manual", 0)
                if is_manual == 1:
                    stats["skipped"] += 1
                    stats["processed"] += 1
                    with _lock:
                        pbar.update(1)
                    continue

                clean_name = str(row.get("clean_name") or "").strip()
                name = str(row.get("name") or "").strip()
                text_for_match = clean_name if clean_name else name

                if not text_for_match:
                    stats["skipped"] += 1
                    stats["processed"] += 1
                    with _lock:
                        pbar.update(1)
                    continue

                # ── 第2步：在 benchmark 表中匹配 ──
                bench = find_matching_benchmark(db_client, text_for_match)

                # ── 第3步：匹配成功则更新 clean_name 和 is_manual=1 ──
                if bench:
                    bench_clean_name = str(bench.get("clean_name") or "").strip()
                    if bench_clean_name:
                        update_name_clean_name_and_manual(
                            db_client, record_id, bench_clean_name, is_manual=1
                        )
                        stats["matched"] += 1
                    else:
                        stats["skipped"] += 1
                else:
                    stats["skipped"] += 1

                stats["processed"] += 1
            except Exception as e:
                stats["error"] += 1
                stats["processed"] += 1
                logger.error(
                    "CN_SIMILARITY 处理失败: id=%s, name=%s, error=%s",
                    row.get("id"),
                    row.get("name"),
                    e,
                    exc_info=True,
                )
            with _lock:
                pbar.update(1)
    except Exception as e:
        logger.error(
            "CN_SIMILARITY 子线程处理失败: start=%d end=%d, error=%s",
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
