"""CFDI数据机构名称清理与映射 run 模块。

职责：
1. 加载配置和初始化
2. 获取 cfdi_institutions 中需要处理的记录总数
3. 根据线程数和处理条数划分任务范围
4. 开启多线程池按任务范围处理
5. 合并 trials_standard_institutions 重复记录（按 clean_name 分组，合并 aliases 并删除重复）
6. 汇总结果
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from typing import Dict, Optional

from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.tqdm import create_tqdm, make_progress_cb_threadsafe
from common.worker import worker_run
from database.cfdi_institutions import count_cfdi_institutions
from database.trials_standard_institutions import merge_duplicates_by_clean_name
from utils.config import load_cidf_config

from .task import task


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """CFDI数据机构名称清理与映射主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        cidf_config = load_cidf_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    log_config = load_log_config(config, section)
    logger.info("  数据库路径: %s", cidf_config.database_path)
    logger.info("  CFDI数据库路径: %s", cidf_config.cfdi_db_path)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 获取需要处理的记录总数

    logger.info("步骤2: 获取 cfdi_institutions 中需要处理的记录总数")
    db = SQLiteClient(cidf_config.cfdi_db_path)
    try:
        total_rows = count_cfdi_institutions(db)
    except Exception as e:
        logger.error("  查询失败: %s", e)
        try:
            db.close()
        except Exception:
            pass
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    finally:
        try:
            db.close()
        except Exception:
            pass

    logger.info("  需要处理的记录总数: %d", total_rows)
    logger.info("-" * 60)

    if total_rows <= 0:
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # endregion

    # region 步骤3: 根据线程数和处理条数划分任务范围

    logger.info("步骤3: 根据线程数和处理条数划分任务范围")
    thread_count = max(1, cidf_config.thread_count)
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
    worker_name = getattr(cidf_config, "name", "") or "CFDI机构名称清理"
    remove_console_handlers(logger)

    inserted = 0
    updated = 0
    skipped = 0
    error = 0
    pbar = create_tqdm(total=total_rows, desc=worker_name, unit="条", position=0, leave=True)
    progress_cb = make_progress_cb_threadsafe(pbar)

    try:
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            future_map = {
                executor.submit(
                    task,
                    start_idx,
                    end_idx,
                    i,
                    cidf_config,
                    logger,
                    progress_cb=progress_cb,
                ): (start_idx, end_idx)
                for i, (start_idx, end_idx) in enumerate(task_ranges, 1)
            }
            for future in as_completed(future_map):
                stats = future.result()
                inserted += stats.get("inserted", 0)
                updated += stats.get("updated", 0)
                skipped += stats.get("skipped", 0)
                error += stats.get("error", 0)
    finally:
        try:
            pbar.refresh()
            pbar.close()
        except Exception:
            pass
        restore_handlers_from_config(logger, log_config)

    logger.info("-" * 60)

    # endregion

    # region 步骤5: 合并 trials_standard_institutions 重复记录

    logger.info("步骤5: 合并 trials_standard_institutions 重复记录（按 clean_name 分组）")
    db_trials = SQLiteClient(cidf_config.database_path, cidf_config)
    try:
        merge_result = merge_duplicates_by_clean_name(db_trials)
        merged_count = merge_result.get("merged", 0)
        deleted_count = merge_result.get("deleted", 0)
        logger.info("  合并分组数: %d", merged_count)
        logger.info("  删除重复记录数: %d", deleted_count)
    except Exception as e:
        logger.error("  合并失败: %s", e)
    finally:
        try:
            db_trials.close()
        except Exception:
            pass
    logger.info("-" * 60)

    # endregion

    # region 步骤6: 汇总结果

    logger.info("步骤6: 汇总结果")
    logger.info("  总处理条数: %d", total_rows)
    logger.info("  新增: %d", inserted)
    logger.info("  更新(省市区地址): %d", updated)
    logger.info("  跳过(已存在且非可更新): %d", skipped)
    logger.info("  错误数: %d", error)
    if total_rows > 0:
        logger.info("  成功率: %.2f%%", ((inserted + updated + skipped) / total_rows * 100))
    logger.info("-" * 60)

    # endregion

    return {
        "ok": error == 0,
        "total": total_rows,
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """CFDI数据机构名称清理与映射 run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
