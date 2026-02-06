"""ChiCTR 历史版本列表解析 run 模块。

职责：
1. 加载配置和初始化
2. 获取 ctr_trials 中 is_update=0 总数，结合 max_count 确定处理条数并打印
3. 根据线程数和处理条数划分任务范围
4. 开启多线程池按任务范围处理
5. 汇总结果
"""

import logging
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from configparser import ConfigParser
from multiprocessing import cpu_count
from typing import Dict, List, Optional, Tuple

from apps.chictr.database.trials import (
    count_is_update_one_and_delete_status_not_two,
    count_is_update_zero,
    reset_all_is_update_to_zero,
)
from apps.chictr.utils.config import load_change_scraper_config
from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run

from .task import task


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """ChiCTR 历史版本列表解析主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        change_scraper_config = load_change_scraper_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    log_config = load_log_config(config, section, log_filename=change_scraper_config.log_filename)
    logger.info("  数据库路径: %s", change_scraper_config.database_path)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 获取 is_update=0 总数，结合 max_count 确定处理条数并打印

    logger.info("步骤2: 获取 ctr_trials 中 is_update=0 数量并确定处理条数")
    db = SQLiteClient(change_scraper_config.database_path, change_scraper_config)
    try:
        total_unupdated = count_is_update_zero(db)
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

    max_count = getattr(change_scraper_config, "max_count", -1)
    if max_count == 1:
        process_count = total_unupdated
    elif max_count > 0:
        process_count = min(max_count, total_unupdated)
    else:
        process_count = total_unupdated

    logger.info("  is_update=0 总条数: %d", total_unupdated)
    logger.info("  max_count: %s", max_count)
    logger.info("  本次处理条数: %d", process_count)
    logger.info("-" * 60)

    if process_count <= 0:
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # endregion

    # region 步骤3: 根据线程数和处理条数划分任务范围

    logger.info("步骤3: 根据线程数和处理条数划分任务范围")
    thread_count = getattr(change_scraper_config, "thread_count", None)
    if thread_count is None:
        thread_count = cpu_count() or 1
        logger.info("  线程数: 自动 = %d", thread_count)
    else:
        thread_count = max(1, int(thread_count))
        logger.info("  线程数: %d", thread_count)

    task_ranges: List[Tuple[int, int]] = split_tasks(process_count, thread_count, start_index=0)
    logger.info("  任务数: %d", len(task_ranges))
    logger.info("  任务范围明细（行索引闭区间 [start, end]）:")
    for i, (start_idx, end_idx) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: [%d, %d] (条数: %d)", i, start_idx, end_idx, end_idx - start_idx + 1)
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 开启多线程池按任务范围处理

    logger.info("步骤4: 开启多线程池按任务范围处理")
    remove_console_handlers(logger)

    results: List[Dict[str, int]] = []
    futures: List[Future[Dict[str, int]]] = []

    try:
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            for i, (start_idx, end_idx) in enumerate(task_ranges, 1):
                futures.append(
                    executor.submit(
                        task,
                        start_idx,
                        end_idx,
                        i,
                        change_scraper_config,
                        logger,
                    )
                )

            pending = set(futures)
            while pending:
                done, pending = wait(pending, timeout=0.1, return_when=FIRST_COMPLETED)
                for f in done:
                    try:
                        res = f.result()
                        if isinstance(res, dict):
                            results.append(res)
                    except Exception as e:
                        logger.error("  线程执行异常: %s", e, exc_info=True)
    finally:
        restore_handlers_from_config(logger, log_config)

    logger.info("-" * 60)

    # endregion

    # region 步骤5: 检查数据记录状态，重置状态

    logger.info("步骤5: 检查数据记录状态，重置状态")
    db = SQLiteClient(change_scraper_config.database_path, change_scraper_config)
    try:
        count = count_is_update_one_and_delete_status_not_two(db)
        logger.info("  is_update=1 且 delete_status!=2 的记录数: %d", count)
        if count == 0:
            updated_rows = reset_all_is_update_to_zero(db)
            logger.info("  总记录数为 0，已将 ctr_trials 表所有记录的 is_update 设置为 0，更新行数: %d", updated_rows)
        else:
            logger.info("  总记录数不为 0，无需重置 is_update")
    except Exception as e:
        logger.error("  查询或更新失败: %s", e, exc_info=True)
    finally:
        try:
            db.close()
        except Exception:
            pass

    logger.info("-" * 60)

    # endregion

    # region 步骤6: 汇总结果

    logger.info("步骤6: 汇总结果")
    total_processed = sum(int(r.get("total_processed", 0)) for r in results)
    total_inserted = sum(int(r.get("inserted", 0)) for r in results)
    total_skipped = sum(int(r.get("skipped", 0)) for r in results)
    total_error = sum(int(r.get("error", 0)) for r in results)

    logger.info("  总处理条数: %d", total_processed)
    logger.info("  写入 ctr_trials_changes 新增: %d", total_inserted)
    logger.info("  跳过(已存在/无数据): %d", total_skipped)
    logger.info("  错误数: %d", total_error)
    if total_processed > 0:
        logger.info(
            "  成功率: %.2f%%",
            ((total_inserted + total_skipped) / total_processed * 100),
        )
    logger.info("-" * 60)

    # endregion

    return {
        "ok": total_error == 0,
        "total": total_processed,
        "inserted": total_inserted,
        "skipped": total_skipped,
        "error": total_error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """ChiCTR 历史版本列表解析 run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
