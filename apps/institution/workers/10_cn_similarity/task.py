"""中文相似度匹配任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。

处理逻辑（按候选集计算并写入相似度表）：
- 仅处理 trials_institution_names 中 category=cn_pure 且 is_manual=0 的记录
- 计算 clean_name 与 benchmark clean_name 列表的相似度（矩阵式批量比对）
- 将所有相似度 >= min_similarity_to_insert 的匹配写入表
- 将结果写入 trials_institution_similarity 表（source_name/target_name/similarity/source/third_party_id）
"""

import logging
import threading
from typing import Dict, Optional

from rapidfuzz import fuzz, process  # pyright: ignore[reportMissingImports]

from common.database import DatabaseConfig, SQLiteClient
from common.tqdm import create_tqdm
from database.trials_institution_names import fetch_cn_similarity_candidates_range
from database.trials_institution_similarity import insert_similarity_rows
from utils.config import CleansingConfig


def _normalize_min_similarity_threshold(v: float) -> float:
    """归一化相似度阈值为 0.0~1.0。

    约定：
    - v <= 0：视为 0.0（不过滤）
    - 0 < v <= 1：直接使用
    - v > 1：兼容按百分制填写（例如 80 表示 0.8）
    """
    try:
        x = float(v)
    except Exception:
        return 0.0
    if x <= 0:
        return 0.0
    if x > 1.0:
        x = x / 100.0
    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return x


def _flush_insert_batch(
    db_client: SQLiteClient,
    *,
    insert_batch: list[tuple[object, object, object, object, object]],
    stats: Dict[str, int],
) -> None:
    """将 insert_batch 批量写入并清空。"""
    if not insert_batch:
        return
    stats["inserted"] += insert_similarity_rows(db_client, insert_batch)
    insert_batch.clear()


def _process_query_batch(
    *,
    db_client: SQLiteClient,
    query_batch: list[tuple[str, str, str]],
    benchmark_clean_names: list[str],
    score_cutoff: float,
    insert_batch: list[tuple[object, object, object, object, object]],
    insert_batch_size: int,
    stats: Dict[str, int],
) -> None:
    """矩阵式计算 query_batch 与 benchmark 的相似度，并把 >= cutoff 的全部写入。

    说明：
    - RapidFuzz score ∈ [0, 100]
    - cdist + score_cutoff 会将低于阈值的分数置为 0
    """
    if not query_batch:
        return

    queries = [q for (q, _, _) in query_batch]

    score_matrix = process.cdist(
        queries,
        benchmark_clean_names,
        scorer=fuzz.WRatio,
        score_cutoff=score_cutoff,
        workers=1,  # 外层已是多线程；避免嵌套并行导致争用/抖动
    )

    for i, (source_name, source, third_party_id) in enumerate(query_batch):
        row_scores = score_matrix[i]
        matched_idx = row_scores.nonzero()[0]
        if len(matched_idx) == 0:
            stats["skipped"] += 1
            continue

        for j in matched_idx:
            jj = int(j)
            target_name = benchmark_clean_names[jj]
            score_01 = round(float(row_scores[jj]) / 100.0, 2)
            insert_batch.append((source_name, target_name, score_01, source, third_party_id))
            if len(insert_batch) >= insert_batch_size:
                _flush_insert_batch(db_client, insert_batch=insert_batch, stats=stats)

    query_batch.clear()


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CleansingConfig,
    logger: logging.Logger,
    *,
    benchmark_clean_names: list[str],
    position: int = 0,
    worker_name: str = "中文相似度匹配",
    pbar_lock: Optional[threading.Lock] = None,
) -> Dict[str, int]:
    """处理指定区间的候选记录，计算相似度并写入 trials_institution_similarity。

    每条记录的处理步骤：
    1. 读取 clean_name（候选集保证 category=cn_pure 且 is_manual=0）；为空则跳过
    2. 与 benchmark clean_name 列表做矩阵式相似度计算
    3. 将所有相似度 >= min_similarity_to_insert 的匹配写入 trials_institution_similarity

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
        包含 processed, inserted, skipped, error 的字典
    """
    _lock = pbar_lock if pbar_lock is not None else threading.Lock()
    db_client: SQLiteClient | None = None
    stats = {"processed": 0, "inserted": 0, "skipped": 0, "error": 0}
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
        rows = fetch_cn_similarity_candidates_range(db_client, start_idx, total)

        # 写库批次大小：避免每条都 commit（会很慢、锁竞争更严重）
        insert_batch: list[tuple[object, object, object, object, object]] = []
        insert_batch_size = 2000

        # 矩阵比对的 query 分块大小：控制内存与单次计算耗时
        query_batch_size = 128
        min_similarity = _normalize_min_similarity_threshold(
            getattr(config, "min_similarity_to_insert", 0.0)
        )
        score_cutoff = min_similarity * 100.0  # RapidFuzz score ∈ [0, 100]

        # 待计算的 query 批次（每项: clean_name, source, third_party_id）
        query_batch: list[tuple[str, str, str]] = []

        for row in rows:
            try:
                clean_name = str(row.get("clean_name") or "").strip()
                if not clean_name:
                    stats["skipped"] += 1
                    stats["processed"] += 1
                    with _lock:
                        pbar.update(1)
                    continue

                source = str(row.get("source") or "").strip()
                third_party_id = str(row.get("third_party_id") or "").strip()
                if not source or not third_party_id:
                    stats["skipped"] += 1
                    stats["processed"] += 1
                    with _lock:
                        pbar.update(1)
                    continue

                # 收集到 query_batch，达到分块后做一次矩阵计算
                query_batch.append((clean_name, source, third_party_id))
                if len(query_batch) >= query_batch_size:
                    _process_query_batch(
                        db_client=db_client,
                        query_batch=query_batch,
                        benchmark_clean_names=benchmark_clean_names,
                        score_cutoff=score_cutoff,
                        insert_batch=insert_batch,
                        insert_batch_size=insert_batch_size,
                        stats=stats,
                    )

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

        # flush：先把剩余 query_batch 处理完，再写入剩余 insert_batch
        _process_query_batch(
            db_client=db_client,
            query_batch=query_batch,
            benchmark_clean_names=benchmark_clean_names,
            score_cutoff=score_cutoff,
            insert_batch=insert_batch,
            insert_batch_size=insert_batch_size,
            stats=stats,
        )
        _flush_insert_batch(db_client, insert_batch=insert_batch, stats=stats)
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
