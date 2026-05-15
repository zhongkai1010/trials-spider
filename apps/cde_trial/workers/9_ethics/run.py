"""CDE 伦理委员会信息提取 run 模块

提供 run 入口及 ThreadPoolExecutor 并发逻辑：
1. 加载配置和初始化
2. 统计所有记录
3. 任务分配
4. 并发执行伦理委员会信息提取任务
5. 结果汇总和统计

该模块负责协调整个伦理委员会信息提取流程，包括配置加载、任务分配和结果统计。
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from typing import Any, Dict, List, Optional, Tuple

from common.database import SQLiteClient
from common.log import remove_console_handlers, restore_handlers_form_section
from common.thread import split_tasks
from common.worker import worker_run
from database.cde_trials import count_parsed_cde_trials
from utils.config import load_ethics_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CDE 伦理委员会信息提取主流程

    执行流程：
    1. 加载配置和初始化
    2. 统计所有记录
    3. 任务分配
    4. 并发执行伦理委员会信息提取任务
    5. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象
        section: 配置节点名称

    Returns:
        包含执行结果统计的字典
    """
    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        ethics_config = load_ethics_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "updated": 0, "error": 0}

    # endregion

    # region 步骤2: 统计所有记录

    logger.info("步骤2: 统计所有记录")
    total_records = 0
    try:
        with SQLiteClient(ethics_config.database_path, ethics_config) as db:
            total_records = count_parsed_cde_trials(db)
        if total_records == 0:
            logger.info("  无待处理记录，跳过")
            return {"ok": True, "total": 0, "updated": 0, "error": 0}
        logger.info("  待处理记录数: %d", total_records)
    except Exception as e:
        logger.error("  获取数据失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "updated": 0, "error": 0}
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 任务分配

    logger.info("步骤3: 任务分配")
    thread_count = max(1, getattr(ethics_config, "thread_count", 10))
    batch_size = max(1, getattr(ethics_config, "batch_size", 100))
    task_ranges: List[Tuple[int, int]] = split_tasks(total_records, thread_count, start_index=0)
    logger.info("  待处理数量: %d，线程数: %d，批量提交条数: %d", total_records, len(task_ranges), batch_size)
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 并发执行任务

    logger.info("步骤4: 并发执行任务")
    updated_total = 0
    error_count = 0

    remove_console_handlers(logger)
    try:
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            future_map = {
                executor.submit(
                    task,
                    start,
                    end,
                    ethics_config,
                    logger,
                    position=thread_idx,
                ): (start, end, thread_idx)
                for thread_idx, (start, end) in enumerate(task_ranges)
            }
            for future in as_completed(future_map):
                start, end, thread_idx = future_map[future]
                try:
                    result = future.result()
                    updated_total += int(result or 0)
                except Exception as e:
                    error_count += 1
                    logger.warning("  区间 [%d,%d] 执行异常: %s", start, end, e, exc_info=True)
    finally:
        restore_handlers_form_section(logger, config, section)

    logger.info("  提取完成: %d 条", updated_total)
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 结果汇总

    logger.info("步骤5: 结果汇总")
    logger.info("  待处理总数: %d", total_records)
    logger.info("  已提取更新: %d", updated_total)
    logger.info("  执行异常数: %d", error_count)

    # endregion

    return {
        "ok": error_count == 0,
        "total": total_records,
        "updated": updated_total,
        "error": error_count,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """CDE 伦理委员会信息提取入口函数。"""
    if logger is None:
        logger = logging.getLogger(__name__)
    return worker_run(section, config, run_func=_run, logger=logger)
