"""NMPA 审评进度 run 模块。

步骤1: 加载配置和初始化
步骤2: 获取处理的总条数
步骤3: 计算每个任务的处理范围
步骤4: 根据任务范围处理任务（多线程，调用 task.py）
步骤5: 汇总结果
"""

import logging
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from configparser import ConfigParser
from typing import Any, Dict, List, Optional, Tuple

from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run
from utils.config import load_review_config

from .task import task


def _get_total_count(config: Any, logger: logging.Logger) -> int:
    """获取待处理总条数。TODO: 从数据库或网页获取。"""
    # TODO: 实现
    return 0


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """审评进度主流程。"""
    logger.info("步骤1: 加载配置和初始化")
    try:
        worker_config = load_review_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    log_config = load_log_config(config, section)
    logger.info("-" * 60)

    logger.info("步骤2: 获取处理的总条数")
    total_count = _get_total_count(worker_config, logger)
    logger.info("  待处理总条数: %d", total_count)
    if total_count <= 0:
        logger.info("  没有需要处理的记录，本 worker 跳过")
        logger.info("-" * 60)
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    logger.info("步骤3: 计算每个任务的处理范围")
    thread_count = worker_config.thread_count
    task_ranges: List[Tuple[int, int]] = split_tasks(total_count, thread_count, start_index=0)
    logger.info("  线程数: %d, 任务数: %d", thread_count, len(task_ranges))
    for i, (s, e) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: [%d, %d] (条数: %d)", i, s, e, e - s + 1)
    logger.info("-" * 60)

    logger.info("步骤4: 根据任务范围处理任务（多线程）")
    remove_console_handlers(logger)
    results: List[Dict[str, int]] = []
    try:
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            futures: List[Future[Dict[str, int]]] = []
            for i, (s, e) in enumerate(task_ranges, 1):
                futures.append(executor.submit(task, s, e + 1, i, worker_config, config, logger))
            pending = set(futures)
            while pending:
                done, pending = wait(pending, timeout=0.1, return_when=FIRST_COMPLETED)
                for f in done:
                    try:
                        r = f.result()
                        if isinstance(r, dict):
                            results.append(r)
                    except Exception as ex:  # noqa: BLE001
                        logger.error("  线程执行异常: %s", ex, exc_info=True)
    finally:
        restore_handlers_from_config(logger, log_config)
    logger.info("-" * 60)

    logger.info("步骤5: 汇总结果")
    ti = sum(int(r.get("inserted", 0)) for r in results)
    ts = sum(int(r.get("skipped", 0)) for r in results)
    te = sum(int(r.get("error", 0)) for r in results)
    logger.info("  总处理数: %d, 新增: %d, 跳过: %d, 失败: %d", ti + ts + te, ti, ts, te)
    logger.info("-" * 60)
    return {"ok": te == 0, "total": ti + ts + te, "inserted": ti, "skipped": ts, "error": te}


def run(section: str, config: ConfigParser, logger: Optional[logging.Logger] = None) -> Dict[str, Any]:
    return worker_run(section, config, run_func=_run, logger=logger)
