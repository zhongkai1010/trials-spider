"""ChiCTR 试验状态检查 run 模块。

职责：
1. 加载配置和初始化
2. 查询 ctr_trials 表 delete_status=0 的所有数据，打印总数
3. 根据 thread_count 和总条数分配任务范围，打印任务范围明细
4. 创建线程池执行任务
5. 汇总结果
"""

import contextlib
import logging
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from configparser import ConfigParser
from typing import Dict, List, Optional, Tuple

from apps.chictr.database.trials import count_delete_status_zero
from apps.chictr.utils.config import load_status_check_config
from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, bool | int]:
    """ChiCTR 试验状态检查主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        status_check_config = load_status_check_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    log_config = load_log_config(config, section, log_filename=status_check_config.log_filename)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 查询 ctr_trials 表 delete_status=0 的所有数据，打印总数

    logger.info("步骤2: 查询 ctr_trials 表 delete_status=0 的所有数据，打印总数")
    with contextlib.closing(SQLiteClient(status_check_config.database_path, status_check_config)) as db:
        total_count = count_delete_status_zero(db)

    logger.info("  待检查状态总数: %d", total_count)
    if total_count <= 0:
        logger.info("  没有需要检查的试验记录，本 worker 跳过")
        logger.info("-" * 60)
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # endregion

    # region 步骤3: 根据 thread_count 和总条数分配任务范围，打印任务范围明细

    logger.info("步骤3: 根据 thread_count 和总条数分配任务范围，打印任务范围明细")
    thread_count = max(1, int(getattr(status_check_config, "thread_count", 5) or 5))
    task_ranges: List[Tuple[int, int]] = split_tasks(total_count, thread_count, start_index=0)
    logger.info("  线程数: %d, 任务数: %d", thread_count, len(task_ranges))
    logger.info("  任务范围分配如下 (索引为 [start, end]，闭区间):")
    for i, (start_idx, end_idx) in enumerate(task_ranges, 1):
        logger.info(
            "    任务 %d: [%d, %d] (条数: %d)",
            i,
            start_idx,
            end_idx,
            end_idx - start_idx + 1,
        )
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 创建线程池执行任务

    logger.info("步骤4: 创建线程池执行任务")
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
                        end_idx + 1,
                        i,
                        status_check_config,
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
                    except Exception as e:  # noqa: BLE001
                        logger.error("  线程执行异常: %s", e, exc_info=True)
    finally:
        restore_handlers_from_config(logger, log_config)

    logger.info("-" * 60)

    # endregion

    # region 步骤5: 汇总结果

    logger.info("步骤5: 汇总结果")
    total_processed = sum(int(r.get("total_processed", 0)) for r in results)
    total_exists = sum(int(r.get("exists", 0)) for r in results)
    total_not_found = sum(int(r.get("not_found", 0)) for r in results)
    total_error = sum(int(r.get("error", 0)) for r in results)

    logger.info("  总处理数: %d", total_processed)
    logger.info("  存在: %d (delete_status=1)", total_exists)
    logger.info("  不存在: %d (delete_status=2)", total_not_found)
    logger.info("  错误数: %d", total_error)
    if total_processed > 0:
        logger.info(
            "  存在率: %.2f%%",
            (total_exists / total_processed) * 100,
        )

    logger.info("-" * 60)

    # endregion

    return {
        "ok": total_error == 0,
        "total": total_processed,
        "inserted": total_exists,
        "skipped": total_not_found,
        "error": total_error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, bool | int]:
    """ChiCTR 试验状态检查 run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
