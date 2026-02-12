"""CN_PURE clean_name 后处理 run 模块。

职责：
1. 加载配置和初始化
2. 获取 trials_institution_names 中 category=cn_pure 的记录总数
3. 根据线程数和处理条数划分任务范围
4. 开启多线程池按任务范围处理
5. 汇总结果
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
from database.names.trials_institution_cn_pure_names import count_cn_pure_names
from utils.config import load_cn_pure_cleansing_config

from .task import task


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """CN_PURE clean_name 后处理主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        cleansing_config = load_cn_pure_cleansing_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": 0}

    log_config = load_log_config(config, section, log_filename=cleansing_config.log_filename)
    logger.info("  数据库路径: %s", cleansing_config.database_path)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 获取需要处理的记录总数

    logger.info("步骤2: 获取 trials_institution_names 中 category=cn_pure 的记录总数")
    db = SQLiteClient(cleansing_config.database_path, cleansing_config)
    try:
        total_rows = count_cn_pure_names(db)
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

    logger.info("  需要处理的记录总数: %d", total_rows)
    logger.info("-" * 60)

    if total_rows <= 0:
        return {"ok": True, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": 0}

    # endregion

    # region 步骤3: 根据线程数和处理条数划分任务范围

    logger.info("步骤3: 根据线程数和处理条数划分任务范围")
    thread_count = max(1, cleansing_config.thread_count)
    logger.info("  线程数: %d", thread_count)

    task_ranges = split_tasks(total_rows, thread_count)
    logger.info("  任务数: %d", len(task_ranges))
    logger.info("  任务范围明细（行索引闭区间 [start, end]）:")
    for i, (start_idx, end_idx) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: [%d, %d] (条数: %d)", i, start_idx, end_idx, end_idx - start_idx + 1)
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 开启多线程池按任务范围处理

    logger.info("步骤4: 开启多线程池按任务范围处理")
    worker_name = getattr(cleansing_config, "name", "") or "CN_PURE清理"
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
                    cleansing_config,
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

    # endregion

    # region 步骤5: 汇总结果

    logger.info("步骤5: 汇总结果")
    logger.info("  总处理条数: %d", total_rows)
    logger.info("  处理: %d", processed)
    logger.info("  更新: %d", updated)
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
        "updated": updated,
        "skipped": skipped,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """CN_PURE clean_name 后处理 run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
