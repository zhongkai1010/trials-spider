"""中文匹配任务处理模块（cn_match）。

提供任务处理函数，供 run.py 按任务范围调用。

处理逻辑（简化版）：
- 仅处理 trials_institution_names 中 category=cn_pure 且 is_manual=0 的记录（候选集）
- run.py 在启动前已预加载 trials_standard_institutions 全量数据并展开 aliases，构建 raw_clean_name 索引
- 本模块仅使用该索引（clean_name 直接查字典）进行匹配，不再访问 standard 表
- 匹配成功则将 standard 的 country/province/city/district/address 回写到 trials_institution_names，并置 is_manual=1
"""

import logging
import threading
from typing import Dict, Mapping, Optional

from common.address import RegionJson
from common.database import DatabaseConfig, SQLiteClient
from common.tqdm import create_tqdm
from database.trials_institution_names import fetch_candidates_range
from utils.cn_match import apply_standard_match, region_fallback_stats
from utils.config import CNMatchConfig


def task(
    start_idx: int,
    end_idx: int,
    thread_id: int,
    config: CNMatchConfig,
    logger: logging.Logger,
    *,
    position: int = 0,
    worker_name: str = "中文匹配",
    pbar_lock: Optional[threading.Lock] = None,
    standard_index: Mapping[str, Dict[str, object]] | None = None,
    standard_region_json: RegionJson | None = None,
) -> Dict[str, int]:
    """处理指定区间的 cn_match 候选记录并回写匹配到的位置信息。

    每条记录的处理步骤：
    1. 读取 clean_name（候选集保证 is_manual=0）；为空则跳过
    2. 用 clean_name 在预加载的 raw_clean_name 索引中查找标准行
    3. 匹配成功则回写 country/province/city/district/address，并置 is_manual=1

    Args:
        start_idx: 起始索引（包含）
        end_idx: 结束索引（包含）
        thread_id: 线程ID（用于日志）
        config: 配置对象
        logger: 日志对象
        position: 进度条位置
        worker_name: 进度条名称
        pbar_lock: 进度条线程锁
        standard_index: run.py 构建的 raw_clean_name -> 标准行 索引（多线程只读共享）
        standard_region_json: 用于从 address 解析省市区

    Returns:
        包含 processed, updated, skipped, error 的字典
    """
    _lock = pbar_lock if pbar_lock is not None else threading.Lock()
    idx: Mapping[str, Dict[str, object]] = standard_index or {}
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
        rows = fetch_candidates_range(db_client, start_idx, total, category="cn_pure", is_manual=0)

        for row in rows:
            try:
                record_id: int = row["id"]

                clean_name = str(row.get("clean_name") or "").strip()

                # ── 第1步：clean_name 为空则跳过 ──
                if not clean_name:
                    stats["skipped"] += 1
                    stats["processed"] += 1
                    with _lock:
                        pbar.update(1)
                    continue

                # ── 第2–4步：标准机构匹配；失败则按 region JSON 回退解析（is_manual=0） ──
                matched = apply_standard_match(db_client, record_id, idx.get(clean_name))
                if matched:
                    stats["updated"] += 1
                    stats["processed"] += 1
                elif standard_region_json is None:
                    stats["skipped"] += 1
                    stats["processed"] += 1
                else:
                    count_processed, outcome = region_fallback_stats(
                        db_client,
                        record_id,
                        row,
                        standard_region_json,
                    )
                    stats[outcome] += 1
                    if count_processed:
                        stats["processed"] += 1
            except Exception as e:
                stats["error"] += 1
                stats["processed"] += 1
                logger.error(
                    "CN_MATCH 处理失败: id=%s, name=%s, error=%s",
                    row.get("id"),
                    row.get("name"),
                    e,
                    exc_info=True,
                )
            with _lock:
                pbar.update(1)
    except Exception as e:
        logger.error(
            "CN_MATCH 子线程处理失败: start=%d end=%d, error=%s",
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
