"""中文相似度匹配任务处理模块。

提供任务处理函数，供 run.py 按任务范围调用。

处理逻辑（按候选集计算并写入相似度表）：
- 仅处理 trials_institution_names 中 category=cn_pure 且 is_manual=0 的记录
- 默认按候选 province+city 在「同省同市标准名 + 标准库未填省」桶内算相似度；候选无省则用全量标准名
- 若最佳匹配相似度 >= min_similarity_to_insert，则写入表；否则跳过
- 将结果写入 trials_institution_similarity 表（source_name/target_name/similarity/source/third_party_id）
- 配置 similarity_followup_above: 相似度严格大于该值的行供后续流程处理
  （本 worker 仅写入 similarity 字段，下游按配置自行筛选）
"""

import logging
import threading
from typing import Dict, Optional

from rapidfuzz import fuzz, process  # pyright: ignore[reportMissingImports]

from common.database import DatabaseConfig, SQLiteClient
from common.tqdm import create_tqdm
from database.trials_institution_names import fetch_candidates_range
from database.trials_institution_similarity import insert_similarity_rows
from utils.similarity import (
    DEFAULT_NUMERIC_TOKEN_MARKERS,
    apply_cn_similarity_adjustments,
    denoise_cn_institution_text,
    normalize_min_similarity_threshold,
    standard_name_pool_for_row,
)
from utils.types import CNSimilarityConfig


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CNSimilarityConfig,
    logger: logging.Logger,
    *,
    standard_clean_names_all: list[str],
    standard_names_by_province_city: dict[tuple[str, str], list[str]],
    standard_names_no_province: list[str],
    standard_region_by_name: dict[str, tuple[int, str, str, str]],
    position: int = 0,
    worker_name: str = "中文相似度匹配",
    pbar_lock: Optional[threading.Lock] = None,
) -> Dict[str, int]:
    """处理指定区间的候选记录，计算相似度并写入 trials_institution_similarity。

    每条记录的处理步骤：
    1. 读取 clean_name（候选集保证 category=cn_pure 且 is_manual=0）；为空则跳过
    2. 按省+市选择标准名称池后与池中名称计算相似度（取最佳匹配）
    3. 若最佳匹配相似度 >= min_similarity_to_insert，则写入 trials_institution_similarity

    Args:
        start_idx: 起始索引（包含）
        end_idx: 结束索引（包含）
        thread_id: 线程ID（用于日志）
        config: 配置对象
        logger: 日志对象
        standard_names_by_province_city: 标准机构按 (省, 市) 分桶的名称列表, 无市则为 (省, "")
        standard_names_no_province: 标准机构未填省的名称列表（去重）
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
        # 为每个线程创建独立数据库连接，避免共享连接导致并发问题。
        db_client = SQLiteClient(
            config.database_path,
            DatabaseConfig(use_wal_mode=config.use_wal_mode, create_if_not_exists=False),
        )
        # 按分配区间分页读取候选记录（category=cn_pure 且 is_manual=0）。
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
        min_similarity = normalize_min_similarity_threshold(getattr(config, "min_similarity_to_insert", 0.0))
        denoise_cache: dict[str, str] = {}

        for row in rows:
            try:
                # 输入字段校验：clean_name/source/third_party_id 缺失直接跳过。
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

                name_pool = standard_name_pool_for_row(
                    source_province,
                    source_city,
                    use_province_bucket=config.similarity_use_province_bucket,
                    standard_clean_names_all=standard_clean_names_all,
                    standard_names_by_province_city=standard_names_by_province_city,
                    standard_names_no_province=standard_names_no_province,
                    fallback_all_when_bucket_empty=config.similarity_fallback_all_when_bucket_empty,
                )
                if not name_pool:
                    stats["skipped"] += 1
                    stats["processed"] += 1
                    with _lock:
                        pbar.update(1)
                    continue

                # 第一步：使用 token_set_ratio 取 Top-K 候选。
                best_target = ""
                best_score_01 = 0.0
                # 相似度主链路：候选/标准先去噪 → rapidfuzz TopK → 数字一致性惩罚 → 前2字一致性加减分。
                query = denoise_cn_institution_text(clean_name)
                # choices 传 dict：key=原始标准名，value=去噪后的标准名。
                # rapidfuzz 返回 (value, score, key)，我们用 key 取回原始标准名用于回填与后续处理。
                choices: dict[str, str] = {}
                for nm in name_pool:
                    if nm in denoise_cache:
                        choices[nm] = denoise_cache[nm]
                        continue
                    dn = denoise_cn_institution_text(nm)
                    denoise_cache[nm] = dn
                    choices[nm] = dn
                top_matches = process.extract(
                    query,
                    choices,
                    scorer=fuzz.token_set_ratio,
                    limit=5,
                )
                # 第二步：对每个候选做数字强校验，不一致则降分。
                best_score_raw = 0.0
                for match in top_matches:
                    candidate_name = str(match[2] or "").strip()
                    if not candidate_name:
                        continue
                    # 对每个候选做原始相似度分数。
                    score_01_raw = float(match[1]) / 100.0
                    # 对每个候选应用统一惩罚/加减分规则（便于后续扩展）。
                    score_01_adjusted = apply_cn_similarity_adjustments(
                        score_01_raw,
                        clean_name,
                        candidate_name,
                        numeric_token_markers=DEFAULT_NUMERIC_TOKEN_MARKERS,
                    )
                    # 更新最佳匹配。
                    if score_01_adjusted > best_score_raw:
                        best_score_raw = score_01_adjusted
                        best_target = candidate_name
                # 阈值判断使用降分后的分数，避免“第一/第二附属医院”误高分。
                if best_target and best_score_raw >= min_similarity:
                    best_score_01 = round(best_score_raw, 2)
                else:
                    best_target = ""

                # 如果最佳匹配不为空，则组装入库批次，攒满 batch_size 后统一写入。
                if best_target:
                    # 根据目标名称回填目标标准机构的 id 与地区信息。
                    target_id, target_province, target_city, target_district = standard_region_by_name.get(
                        best_target, (None, "", "", "")
                    )

                    # 组装入库批次，攒满 batch_size 后统一写入。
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

        # 处理最后一批未满 batch_size 的残留数据。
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
