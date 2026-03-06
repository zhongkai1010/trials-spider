"""中文地址解析 run 模块。

职责：
1. 加载配置和初始化
2. 获取候选记录总数（默认：category=cn_pure 且 is_manual=0）
3. 根据线程数和处理条数划分任务范围
4. 加载区域基础 JSON 数据
5. 开启多线程池按任务范围处理
6. 汇总结果
"""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from pathlib import Path
from typing import Dict, Optional

from common.address import load_region_json
from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run
from database.trials_institution_names import count_candidates
from utils.config import load_cn_address_config

from .task import task


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """中文地址解析主流程。"""

    logger.info("步骤1: 加载配置和初始化")
    try:
        addr_config = load_cn_address_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": 0}

    log_config = load_log_config(config, section)
    logger.info("  数据库路径: %s", addr_config.database_path)
    logger.info("-" * 60)

    logger.info("步骤2: 获取候选记录总数（category=cn_pure 且 is_manual=0）")
    db = SQLiteClient(addr_config.database_path, addr_config)
    try:
        total_rows = count_candidates(db, category="cn_pure", is_manual=0)
    except Exception as e:
        logger.error("  查询失败: %s", e)
        try:
            db.close()
        except Exception:
            pass
        return {"ok": False, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": 0}
    finally:
        try:
            db.close()
        except Exception:
            pass

    logger.info("  需要处理的候选记录总数: %d", total_rows)
    logger.info("-" * 60)

    if total_rows <= 0:
        return {"ok": True, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": 0}

    logger.info("步骤3: 根据线程数和处理条数划分任务范围")
    thread_count = max(1, addr_config.thread_count)
    logger.info("  线程数: %d", thread_count)

    task_ranges = split_tasks(total_rows, thread_count)
    logger.info("  任务数: %d", len(task_ranges))
    logger.info("  任务范围明细（行索引闭区间 [start, end]）:")
    for i, (start_idx, end_idx) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: [%d, %d] (条数: %d)", i, start_idx, end_idx, end_idx - start_idx + 1)
    logger.info("-" * 60)

    logger.info("步骤4: 加载区域基础 JSON 数据")
    json_path_str = (addr_config.address_json_path or "").strip()
    if not json_path_str:
        logger.error("  [cn_address] address_json_path 未配置，无法加载区域基础数据")
        return {"ok": False, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": total_rows}
    json_path = Path(json_path_str)
    if not json_path.is_absolute():
        json_path = Path(__file__).resolve().parent.parent.parent / json_path
    try:
        region_data = load_region_json(json_path)
    except Exception as e:  # noqa: BLE001
        logger.error("  加载区域基础 JSON 失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": total_rows}
    logger.info("-" * 60)

    logger.info("步骤5: 开启多线程池按任务范围处理")
    worker_name = getattr(addr_config, "name", "") or "中文地址解析"
    remove_console_handlers(logger)

    processed = 0
    updated = 0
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
                    addr_config,
                    region_data,
                    logger,
                    position=i - 1,
                    worker_name=worker_name,
                    pbar_lock=pbar_lock,
                ): (start_idx, end_idx)
                for i, (start_idx, end_idx) in enumerate(task_ranges, 1)
            }
            for future in as_completed(future_map):
                stats = future.result()
                processed += stats.get("processed", 0)
                updated += stats.get("updated", 0)
                skipped += stats.get("skipped", 0)
                error += stats.get("error", 0)
    finally:
        restore_handlers_from_config(logger, log_config)

    logger.info("-" * 60)
    logger.info("步骤6: 汇总结果")
    logger.info("  总处理条数: %d", total_rows)
    logger.info("  处理: %d", processed)
    logger.info("  更新: %d", updated)
    logger.info("  跳过: %d", skipped)
    logger.info("  错误数: %d", error)
    if total_rows > 0:
        logger.info("  成功率: %.2f%%", ((processed - error) / total_rows * 100))
    logger.info("-" * 60)

    return {
        "ok": error == 0,
        "total": total_rows,
        "processed": processed,
        "updated": updated,
        "skipped": skipped,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """中文地址解析 run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)

