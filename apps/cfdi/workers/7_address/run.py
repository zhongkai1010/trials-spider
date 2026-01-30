"""CFDI 地址解析 run 模块

提供 run 入口及执行逻辑（由 common.worker.worker_run 统一调度）：
1. 加载配置和初始化
2. 读取待解析记录
3. 分解任务
4. 并发执行解析任务
5. 结果汇总和统计
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from contextlib import closing
from dataclasses import replace
from typing import Any, Dict, Optional

from common.database import SQLiteClient, database_config_from_config
from common.log import get_log_config_from_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run
from database.institution import get_all_institutions_with_address
from utils.config import load_address_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CFDI 地址解析主流程。数据库可由 main 中 run_with_database 预先初始化。"""
    # region 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    address_config = load_address_config(config, logger)
    database_config = database_config_from_config(config)
    thread_count = address_config.thread_count
    logger.info("-" * 60)
    # endregion

    # region 步骤2: 读取待解析记录
    logger.info("步骤2: 读取待解析记录")

    address_success = 0
    address_error = 0

    with closing(SQLiteClient(database_config.database_path, database_config)) as db:
        rows = get_all_institutions_with_address(db)
    total_count = len(rows)

    if total_count == 0:
        logger.info("  没有需要处理的地址记录")
    else:
        logger.info("  地址记录读取完成，总数 = %d", total_count)
    logger.info("-" * 60)
    # endregion

    # region 步骤3: 分解任务
    logger.info("步骤3: 分解任务")

    if total_count > 0:
        task_ranges = split_tasks(total_count, thread_count, start_index=0)
        logger.info("  线程数: %d", thread_count)
        logger.info("  任务数: %d", len(task_ranges))
        logger.info("  任务分配:")
        for i, (s, e) in enumerate(task_ranges, 1):
            logger.info("    任务 %d: start_index=%d, end_index=%d", i, s, e)
    else:
        logger.info("  待处理数=0，跳过分解")
    logger.info("-" * 60)
    # endregion

    # region 步骤4: 并发执行解析任务
    logger.info("步骤4: 并发执行解析任务")

    try:
        if total_count == 0:
            logger.info("  跳过并发执行")
        else:
            remove_console_handlers(logger)
            executor = ThreadPoolExecutor(max_workers=thread_count)
            try:
                futures = {
                    executor.submit(
                        task,
                        rows[s : e + 1],
                        database_config,
                        logger,
                        i,
                    ): (s, e)
                    for i, (s, e) in enumerate(task_ranges, 1)
                }
                for future in as_completed(futures):
                    su, err = future.result()
                    address_success += su
                    address_error += err
                logger.info("  地址解析任务完成，成功=%d，失败=%d", address_success, address_error)
            except KeyboardInterrupt:
                logger.warning("\n" + "-" * 60)
                logger.warning("  收到中断信号（Ctrl+C）")
                logger.warning("-" * 60)
                executor.shutdown(wait=False)
                raise
            finally:
                executor.shutdown(wait=True)
    except Exception as e:
        logger.error("  地址解析任务失败: %s", e, exc_info=True)

    finally:
        # 恢复控制台 / 文件 handler 时，继续使用 address 节点里的 log_filename
        worker_log_filename = (address_config.log_filename or "").strip() or None
        log_config = get_log_config_from_config(config, section=section)
        if worker_log_filename is not None:
            log_config = replace(log_config, log_filename=worker_log_filename)
        log_config = replace(log_config, clear_all=False)
        restore_handlers_from_config(logger, log_config)
    logger.info("-" * 60)
    # endregion

    # region 步骤5: 结果汇总和统计
    logger.info("步骤5: 结果汇总和统计")

    total_processed = address_success + address_error

    logger.info("  地址解析任务: 成功=%d，失败=%d", address_success, address_error)
    logger.info("  总处理数: %d", total_processed)
    logger.info(
        "  总成功率: %.2f%%",
        (address_success / total_processed * 100) if total_processed > 0 else 0,
    )

    return {
        "ok": True,
        "total": total_processed,
        "inserted": address_success,
        "skipped": 0,
        "error": address_error,
    }
    # endregion


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """CFDI 地址解析 run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
