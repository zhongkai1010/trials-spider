"""中文相似度匹配任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。

处理逻辑（按候选集计算并写入相似度表）：
- 仅处理 trials_institution_names 中 category=cn_pure 且 is_manual=0 的记录
- 计算 clean_name 与 benchmark clean_name 列表的相似度（取最佳匹配）
- 若最佳匹配相似度 >= min_similarity_to_insert，则写入表；否则跳过
- 将结果写入 trials_institution_similarity 表（source_name/target_name/similarity/source/third_party_id）
"""

import logging
import threading
from typing import Dict, Optional

from rapidfuzz import fuzz, process  # pyright: ignore[reportMissingImports]

from common.database import DatabaseConfig, SQLiteClient
from common.tqdm import create_tqdm
from database.trials_institution_names import fetch_candidates_range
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


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CleansingConfig,
    logger: logging.Logger,
    *,
    benchmark_clean_names_by_province: dict[str, list[str]],
    benchmark_clean_names_all: list[str],
    benchmark_region_by_name: dict[str, tuple[int, str, str, str]],
    position: int = 0,
    worker_name: str = "中文相似度匹配",
    pbar_lock: Optional[threading.Lock] = None,
) -> Dict[str, int]:
    """处理指定区间的候选记录，计算相似度并写入 trials_institution_similarity。

    每条记录的处理步骤：
    1. 读取 clean_name（候选集保证 category=cn_pure 且 is_manual=0）；为空则跳过
    2. 与 benchmark clean_name 列表计算相似度（取最佳匹配）
    3. 若最佳匹配相似度 >= min_similarity_to_insert，则写入 trials_institution_similarity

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
        rows = fetch_candidates_range(db_client, start_idx, total, category="cn_pure", is_manual=0)

        # 对应 insert_similarity_rows 的参数结构（见 trials_institution_similarity.py）
        # (source_name,
        #  source_name_len,
        #  source_province, source_city, source_district,
        #  target_name,
        #  target_name_len,
        #  target_province, target_city, target_district,
        #  similarity,
        #  source,
        #  third_party_id,
        #  target_id)
        insert_batch: list[tuple[object, ...]] = []
        batch_size = 200
        min_similarity = _normalize_min_similarity_threshold(
            getattr(config, "min_similarity_to_insert", 0.0)
        )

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

                source_province = str(row.get("province") or "").strip()
                source_city = str(row.get("city") or "").strip()
                source_district = str(row.get("district") or "").strip()

                province = source_province
                # 优先使用同 province 的 benchmark 桶；若缺失/未命中则回退全量
                candidates = benchmark_clean_names_by_province.get(province) or benchmark_clean_names_all
                # 同时把 province 为空的 benchmark 作为“通用候选”补充进来（不重复）
                if province and "" in benchmark_clean_names_by_province:
                    common = benchmark_clean_names_by_province.get("") or []
                    if common:
                        # 为避免每条记录都 set 去重，只有当 common 存在时才合并
                        merged = list(candidates)
                        existing = set(merged)
                        for n in common:
                            if n not in existing:
                                merged.append(n)
                        candidates = merged

                # RapidFuzz 返回 score ∈ [0, 100]，这里统一转成 [0, 1] 存表
                best_target = ""
                best_score_01 = 0.0
                match = process.extractOne(clean_name, candidates, scorer=fuzz.WRatio)
                if match:
                    # 先按未四舍五入的 raw 值做阈值判断，避免 rounding 导致边界误判
                    score_01_raw = float(match[1]) / 100.0
                    if score_01_raw >= min_similarity:
                        best_target = str(match[0] or "").strip()
                        best_score_01 = round(score_01_raw, 2)

                if best_target:
                    # 目标侧地区与 ID
                    target_id: int | None
                    target_province: str
                    target_city: str
                    target_district: str
                    target_id, target_province, target_city, target_district = benchmark_region_by_name.get(
                        best_target, (None, "", "", "")
                    )

                    insert_batch.append(
                        (
                            clean_name,
                            len(clean_name),
                            source_province,
                            source_city,
                            source_district,
                            best_target,
                            len(best_target),
                            target_province,
                            target_city,
                            target_district,
                            best_score_01,
                            source,
                            third_party_id,
                            target_id,
                        )
                    )
                    if len(insert_batch) >= batch_size:
                        stats["inserted"] += insert_similarity_rows(db_client, insert_batch)
                        insert_batch.clear()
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

        # flush
        if insert_batch:
            stats["inserted"] += insert_similarity_rows(db_client, insert_batch)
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
