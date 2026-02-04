"""CDE 注销记录检测 run 模块（异步 Playwright 版）

提供 run 入口及主流程逻辑：
1. 加载配置和初始化
2. 获取 cde_trials 中 delete_status=0 的总数
3. 根据总数与 thread_count 计算任务范围
4. 使用 async_playwright 并发访问链接（每个 range 一个任务），判断存在/已删除
5. task 内按 batch_tab_count 批量更新 delete_status（1=存在，2=已删除）
6. 结果汇总
"""

import asyncio
import logging
from contextlib import closing
from typing import Any, Dict, List, Optional, Tuple

from playwright.async_api import async_playwright

from common.database import SQLiteClient
from common.log import remove_console_handlers, restore_handlers_form_section
from common.thread import split_tasks
from common.worker import worker_run_async
from database.trials import (
    count_unconfirmed_cde_trials,
    fetch_registration_numbers_unconfirmed,
)
from utils.config import load_unregister_config

from .task import task


async def _run_async(section: str, config, logger: logging.Logger) -> Dict[str, Any]:
    """CDE 注销记录检测异步主流程（Playwright）。"""
    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        unregister_config = load_unregister_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "updated": 0, "error": 0}

    database_path_str = (unregister_config.database_path or "").strip()
    if not database_path_str:
        logger.error("  数据库路径不能为空")
        return {"ok": False, "total": 0, "updated": 0, "error": 0}
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 获取 delete_status=0 的总数

    logger.info("步骤2: 获取 delete_status=0 的总数")
    total_unconfirmed = 0
    reg_numbers: List[str] = []
    try:
        with closing(SQLiteClient(database_path_str, unregister_config)) as db:
            total_unconfirmed = count_unconfirmed_cde_trials(db)
            if total_unconfirmed == 0:
                logger.info("  无待确认记录（delete_status=0），跳过")
                return {"ok": True, "total": 0, "updated": 0, "error": 0}
            reg_numbers = fetch_registration_numbers_unconfirmed(db)
        logger.info("  delete_status=0 总数: %d", total_unconfirmed)
    except Exception as e:
        logger.error("  获取数据失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "updated": 0, "error": 0}
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 根据总数和 thread_count 计算任务范围

    logger.info("步骤3: 根据总数和 thread_count 计算任务范围")
    thread_count = max(1, getattr(unregister_config, "thread_count", 20))
    task_ranges: List[Tuple[int, int]] = split_tasks(len(reg_numbers), thread_count, start_index=0)
    logger.info("  待处理数量: %d，线程数: %d", len(reg_numbers), len(task_ranges))
    for idx, (s, e) in enumerate(task_ranges):
        logger.debug("  区间 %d: [%d, %d]", idx, s, e)
    logger.info("-" * 60)

    # endregion

    # region 步骤4: async_playwright 并发执行 task

    logger.info("步骤4: async_playwright 并发执行 task")
    target_url = unregister_config.target_url or ""
    batch_tab_count = max(1, getattr(unregister_config, "batch_tab_count", 10))
    worker_name = getattr(unregister_config, "name", "") or "注销记录检测"
    updated_total = 0
    error_count = 0

    remove_console_handlers(logger)
    try:
        async with async_playwright() as playwright:
            tasks = [
                task(
                    start,
                    end,
                    reg_numbers,
                    unregister_config,
                    logger,
                    playwright=playwright,
                    position=thread_idx,
                    batch_tab_count=batch_tab_count,
                    worker_name=worker_name,
                    target_url=target_url,
                )
                for thread_idx, (start, end) in enumerate(task_ranges)
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for (start, end), res in zip(task_ranges, results):
                if isinstance(res, BaseException):
                    error_count += 1
                    logger.warning("  区间 [%d,%d] 执行异常: %s", start, end, res, exc_info=True)
                    continue
                updated_total += int(res or 0)
    finally:
        restore_handlers_form_section(logger, config, section)

    logger.info("  delete_status 更新完成: %d 条", updated_total)
    logger.info("-" * 60)

    # endregion

    # region 步骤6: 结果汇总

    logger.info("步骤6: 结果汇总")
    logger.info("  待确认总数: %d", total_unconfirmed)
    logger.info("  已更新 delete_status: %d", updated_total)
    logger.info("  区间执行异常数: %d", error_count)

    # endregion

    return {
        "ok": error_count == 0,
        "total": total_unconfirmed,
        "updated": updated_total,
        "error": error_count,
    }


def run(
    section: str,
    config,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    return worker_run_async(section, config, run_func=_run_async, logger=logger)
