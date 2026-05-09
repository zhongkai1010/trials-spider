"""CDE 滚动更新 run 模块

提供 run 入口及 asyncio.gather 并发逻辑：
1. 加载配置和初始化
2. 初始化更新位置
3. 计算更新范围
4. 执行下载
5. 更新状态文件
6. 结果汇总和统计

该模块负责协调整个滚动更新流程,包括配置加载、任务分配、状态更新和结果统计。
"""

import asyncio
import logging
import shutil
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from playwright.async_api import async_playwright

from apps.cde_trial.constants import LAST_UPDATED_COUNT_KEY, TOTAL_ITEMS_KEY
from common.file import read_status_value, write_status_value
from common.log import (
    remove_console_handlers,
    restore_handlers_form_section,
)
from common.thread import split_tasks
from common.worker import worker_run_async
from utils.browser import get_trial_total_items
from utils.config import load_update_config

from .task import task


async def _run_async(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """CDE 滚动更新异步主流程

    执行流程：
    1. 初始化配置
    2. 获取总记录数
    3. 获取最后更新总记录数
    4. 获取最后更新记录个数
    5. 计算最大记录数
    6. 计算更新范围
    7. 开始分配任务
    8. 开始执行下载任务
    9. 更新状态文件
    10. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 初始化配置")

    try:
        update_config = load_update_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # endregion

    # region 步骤2: 获取总记录数

    logger.info("步骤2: 获取总记录数")

    total_items = await get_trial_total_items(update_config.target_url, update_config, logger)
    if total_items <= 0:
        logger.error("  获取当前总记录数失败,任务终止")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("  当前总记录数获取成功: %d", total_items)

    raw_total_items = read_status_value(
        Path(update_config.download_dir) / update_config.status_file,
        TOTAL_ITEMS_KEY,
        logger,
        "获取历史总记录数据",
    )
    if raw_total_items is None:
        logger.info("  历史总记录数为空,使用当前总记录数,当前总记录数: %d", total_items)
        raw_total_items = total_items
    else:
        logger.info("  历史总记录数: %d", raw_total_items)

    diff_items = total_items - raw_total_items
    if diff_items > 0:
        logger.info("  总记录数增加了 %d 条", diff_items)
    else:
        logger.info("  总记录数减少了 %d 条", diff_items)

    logger.info("-" * 60)

    # endregion

    # region 步骤3: 获取最后更新记录个数

    logger.info("步骤3: 获取最后更新记录个数")

    status_file_path = Path(update_config.download_dir) / update_config.status_file

    raw_last_updated_count = read_status_value(
        status_file_path,
        LAST_UPDATED_COUNT_KEY,
        logger,
        "最后更新的记录个数",
    )
    if raw_last_updated_count is None:
        raw_last_updated_count = raw_total_items
        logger.info("  历史最后更新的记录个数: 无,使用历史总记录数 %d", raw_total_items)
    else:
        logger.info("  历史最后更新的记录个数: %d", raw_last_updated_count)

    if raw_last_updated_count == 0:
        logger.info("  历史最后更新的记录个数为 0, 不进行更新,任务终止")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if diff_items > 0 or diff_items < 0:
        raw_last_updated_count = raw_last_updated_count + diff_items
        logger.info("  总记录数有更新, 最后更新的记录个数: %d", raw_last_updated_count)

    logger.info("-" * 60)

    # endregion

    # region 步骤4 计算需要处理的个数

    logger.info("步骤4: 计算需要处理的个数")

    handle_count = update_config.max_quantity

    if handle_count == -1:
        download_path = Path(update_config.download_dir)
        if download_path.exists():
            logger.info("配置 max_quantity=-1，清空下载目录: %s", download_path)
            for item in download_path.iterdir():
                try:
                    if item.is_file() or item.is_symlink():
                        item.unlink()
                    elif item.is_dir():
                        shutil.rmtree(item)
                except Exception as e:
                    logger.warning("  删除 %s 失败: %s", item, e)
            logger.info("  下载目录已清空")

    logger.info("  配置需要处理的个数: %d", handle_count)

    if handle_count == -1:
        handle_count = raw_total_items + diff_items
        logger.info("  配置需要处理的个数为 -1,使用历史总记录数 + 增加的记录数 %d", handle_count)
    else:
        logger.info("  配置需要处理的个数为 %d", handle_count)
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 计算本次需要处理的记录范围

    logger.info("步骤5: 计算本次需要处理的记录范围")

    # 范围：从当前总记录数往前数 handle_count 条
    end_count = raw_last_updated_count
    start_count = end_count - handle_count + diff_items + 1
    if start_count < 1:
        start_count = 1
        logger.info("  起始个数 < 1,调整为 1,结束个数 = %d", end_count)
    else:
        if diff_items > 0:
            start_count = start_count + diff_items
            logger.info("  总记录数有更新, 起始个数: %d,结束个数: %d", start_count, end_count)
        else:
            logger.info("  总记录数没有更新, 起始个数: %d,结束个数: %d", start_count, end_count)
    logger.info("  记录范围: [%d-%d]", start_count, end_count)
    logger.info("-" * 60)

    # endregion

    # region 步骤7: 执行下载

    logger.info("步骤7: 开始分配任务")
    # 步骤5.1：计算线程处理范围（按 thread_count 对“记录/页码范围”切分）
    total_pages = end_count - start_count + 1
    task_ranges: List[Tuple[int, int]] = split_tasks(total_pages, update_config.thread_count, start_index=start_count)
    logger.info("  本轮处理记录数: %d", total_pages)
    logger.info("  线程任务数: %d", len(task_ranges))
    logger.info("  线程任务分配:")
    for i, (ps, pe) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: start_page=%d, end_page=%d", i, ps, pe)
    logger.info("-" * 60)

    # endregion

    # region 步骤8: 开始执行下载任务

    logger.info("步骤7: 开始执行下载任务")
    remove_console_handlers(logger)
    total_processed = 0
    total_success = 0
    total_error = 0

    try:
        async with async_playwright() as playwright:
            coros = [
                task(
                    task_start_page,
                    task_end_page,
                    update_config,
                    logger,
                    playwright=playwright,
                    position=i,
                    total_items=raw_total_items,
                )
                for i, (task_start_page, task_end_page) in enumerate(task_ranges)
            ]

            # 并发执行任务
            logger.info("  启动 %d 个并发任务", len(coros))
            results = await asyncio.gather(*coros, return_exceptions=True)

            # 处理任务结果
            logger.info("  任务执行完成,开始处理结果...")
            for i, res in enumerate(results):
                task_start_page, task_end_page = task_ranges[i]
                if isinstance(res, Exception):
                    logger.error("任务 [%d-%d] 执行异常: %s", task_start_page, task_end_page, res, exc_info=True)
                    total_error += task_end_page - task_start_page + 1
                elif isinstance(res, dict):
                    # res 是 Dict[str, int] 类型
                    processed = res.get("processed", 0)
                    success = res.get("success", 0)
                    error = res.get("error", 0)
                    total_processed += processed
                    total_success += success
                    total_error += error
                    logger.info(
                        "任务 [%d-%d]: 处理=%d, 成功=%d, 失败=%d",
                        task_start_page,
                        task_end_page,
                        processed,
                        success,
                        error,
                    )
                else:
                    logger.warning("任务 [%d-%d] 返回了未知类型的结果: %s", task_start_page, task_end_page, type(res))
                    total_error += task_end_page - task_start_page + 1
    finally:
        restore_handlers_form_section(logger, config, section)

    logger.info("-" * 60)

    # endregion

    # region 步骤8: 更新状态文件

    logger.info("步骤8: 更新状态文件")

    # 仅当本轮有处理时更新 last_updated_count 为本次范围终点（当前总记录数）
    write_status_value(
        status_file_path,
        LAST_UPDATED_COUNT_KEY,
        start_count - 1,
        logger,
        "最后更新的记录个数",
    )

    write_status_value(
        Path(update_config.download_dir) / update_config.status_file,
        TOTAL_ITEMS_KEY,
        total_items,
        logger,
        "最后更新的总记录数",
    )

    logger.info("-" * 60)

    # endregion

    # region 步骤10: 结果汇总和统计

    logger.info("步骤9: 结果汇总和统计")
    logger.info("  总处理页数: %d", total_processed)
    logger.info("  成功页数: %d", total_success)
    logger.info("  失败页数: %d", total_error)
    if total_processed > 0:
        success_rate = (total_success / total_processed) * 100
        logger.info("  成功率: %.2f%%", success_rate)

    # endregion

    return {
        "ok": total_error == 0,
        "total": total_processed,
        "inserted": total_success,
        "skipped": 0,
        "error": total_error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    return worker_run_async(section, config, run_func=_run_async, logger=logger)
