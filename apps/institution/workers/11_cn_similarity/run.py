"""中文相似度匹配 run 模块。

职责：
1. 加载配置和初始化
2. 预加载 trials_benchmark_institutions 的所有 clean_name
3. 获取候选记录总数（trials_institution_names: category=cn_pure 且 is_manual=0）
4. 根据线程数和处理条数划分任务范围
5. 开启多线程池按任务范围处理
6. 汇总结果
"""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from typing import Dict, Optional

from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run
from database.trials_benchmark_institutions import fetch_all_benchmark_names_with_region_and_id
from database.trials_institution_names import count_candidates
from utils.config import load_cn_similarity_config

from .task import task


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """中文相似度匹配主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        similarity_config = load_cn_similarity_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "processed": 0, "matched": 0, "skipped": 0, "error": 0}

    log_config = load_log_config(config, section, log_filename=similarity_config.log_filename)
    logger.info("  数据库路径: %s", similarity_config.database_path)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 获取需要处理的记录总数

    logger.info("步骤2: 预加载 benchmark 名称与地区信息")
    db = SQLiteClient(similarity_config.database_path, similarity_config)
    try:
        benchmark_pairs = fetch_all_benchmark_names_with_region_and_id(db)
    except Exception as e:
        logger.error("  查询失败: %s", e)
        try:
            db.close()
        except Exception:
            pass
        return {"ok": False, "total": 0, "processed": 0, "inserted": 0, "skipped": 0, "error": 0}
    finally:
        try:
            db.close()
        except Exception:
            pass

    # province -> names，及 name -> (id, province, city, district)
    benchmark_clean_names_by_province: dict[str, list[str]] = {}
    benchmark_clean_names_all: list[str] = []
    benchmark_region_by_name: dict[str, tuple[int, str, str, str]] = {}
    seen_all: set[str] = set()
    for bid, province, city, district, name in benchmark_pairs:
        benchmark_region_by_name[name] = (bid, province, city, district)
        if province not in benchmark_clean_names_by_province:
            benchmark_clean_names_by_province[province] = []
        benchmark_clean_names_by_province[province].append(name)
        if name not in seen_all:
            seen_all.add(name)
            benchmark_clean_names_all.append(name)

    logger.info("  benchmark 名称数量(全量去重): %d", len(benchmark_clean_names_all))
    logger.info("  benchmark province 桶数量: %d", len(benchmark_clean_names_by_province))
    logger.info(
        "  写入阈值 min_similarity_to_insert: %.4f (0.0~1.0; 0.0=不过滤)",
        getattr(similarity_config, "min_similarity_to_insert", 0.0),
    )
    logger.info("-" * 60)

    if not benchmark_clean_names_all:
        return {"ok": True, "total": 0, "processed": 0, "inserted": 0, "skipped": 0, "error": 0}

    # endregion

    # region 步骤3: 获取候选记录总数（cn_pure & is_manual=0）

    logger.info("步骤3: 获取候选记录总数（category=cn_pure 且 is_manual=0）")
    db = SQLiteClient(similarity_config.database_path, similarity_config)
    try:
        total_rows = count_candidates(db, category="cn_pure", is_manual=0)
    except Exception as e:
        logger.error("  查询失败: %s", e)
        try:
            db.close()
        except Exception:
            pass
        return {"ok": False, "total": 0, "processed": 0, "inserted": 0, "skipped": 0, "error": 0}
    finally:
        try:
            db.close()
        except Exception:
            pass

    logger.info("  需要处理的候选记录总数: %d", total_rows)
    logger.info("-" * 60)

    if total_rows <= 0:
        return {"ok": True, "total": 0, "processed": 0, "inserted": 0, "skipped": 0, "error": 0}

    # endregion

    # region 步骤4: 根据线程数和处理条数划分任务范围

    logger.info("步骤4: 根据线程数和处理条数划分任务范围")
    thread_count = max(1, similarity_config.thread_count)
    logger.info("  线程数: %d", thread_count)

    task_ranges = split_tasks(total_rows, thread_count)
    logger.info("  任务数: %d", len(task_ranges))
    logger.info("  任务范围明细（行索引闭区间 [start, end]）:")
    for i, (start_idx, end_idx) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: [%d, %d] (条数: %d)", i, start_idx, end_idx, end_idx - start_idx + 1)
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 开启多线程池按任务范围处理

    logger.info("步骤5: 开启多线程池按任务范围处理")
    worker_name = getattr(similarity_config, "name", "") or "中文相似度匹配"
    remove_console_handlers(logger)

    processed = 0
    inserted = 0
    skipped = 0
    error = 0
    pbar_lock = threading.Lock()

    try:
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            future_map = {
                executor.submit(
                    task,
                    start_idx,
                    end_idx,
                    i,
                    similarity_config,
                    logger,
                    benchmark_clean_names_by_province=benchmark_clean_names_by_province,
                    benchmark_clean_names_all=benchmark_clean_names_all,
                    benchmark_region_by_name=benchmark_region_by_name,
                    position=i - 1,
                    worker_name=worker_name,
                    pbar_lock=pbar_lock,
                ): (start_idx, end_idx)
                for i, (start_idx, end_idx) in enumerate(task_ranges, 1)
            }
            for future in as_completed(future_map):
                stats = future.result()
                processed += stats.get("processed", 0)
                inserted += stats.get("inserted", 0)
                skipped += stats.get("skipped", 0)
                error += stats.get("error", 0)
    finally:
        restore_handlers_from_config(logger, log_config)

    logger.info("-" * 60)

    # endregion

    # region 步骤6: 汇总结果

    logger.info("步骤6: 汇总结果")
    logger.info("  总处理条数: %d", total_rows)
    logger.info("  处理: %d", processed)
    logger.info("  写入相似度: %d", inserted)
    logger.info("  跳过: %d", skipped)
    logger.info("  错误数: %d", error)
    if total_rows > 0:
        logger.info("  成功率: %.2f%%", ((processed - error) / total_rows * 100))
    logger.info("-" * 60)

    # endregion

    return {
        "ok": error == 0,
        "total": total_rows,
        "processed": processed,
        "inserted": inserted,
        "skipped": skipped,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """中文相似度匹配 run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
