"""CDE 数据解析 run 模块

提供 run 入口及 ThreadPoolExecutor 并发逻辑：
1. 加载配置和初始化
2. 数据库初始化
3. 获取文件清单
4. 任务分配
5. 并发执行解析任务
6. 结果汇总和统计

该模块负责协调整个数据解析流程，包括配置加载、任务分配和结果统计。
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

from common.log import remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from constants import APP_NAME
from database.db import initialize_database_and_table
from utils.config import load_parser_config
from utils.file import (
    get_html_files,
    process_and_validate_file_list,
)

from .task import task


def _run(logger: logging.Logger, config: ConfigParser) -> Dict[str, Any]:
    """CDE 数据解析主流程

    执行流程：
    1. 加载配置和初始化
    2. 数据库初始化
    3. 获取文件清单
    4. 任务分配
    5. 并发执行解析任务
    6. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    parser_config = load_parser_config(config)
    parser_dir = parser_config.get("parser_dir")
    database_path = parser_config.get("database_path")
    delete_source_file = parser_config.get("delete_source_file", False)
    save_dir = parser_config.get("save_dir")
    create_if_not_exists = parser_config.get("create_if_not_exists", True)
    use_wal_mode = parser_config.get("use_wal_mode", True)
    sort_by = parser_config.get("sort_by", "name")
    sort_order = parser_config.get("sort_order", "asc")
    thread_count = parser_config.get("thread_count", 1)
    thread_count = int(thread_count) if thread_count else 1
    if thread_count < 1:
        thread_count = 1

    # 验证配置
    if parser_dir is None or database_path is None:
        logger.error("  解析目录或数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if delete_source_file and not (save_dir is not None and str(save_dir).strip()):
        logger.error("  删除前备份目录(save_dir)必填")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 处理备份目录
    if delete_source_file and save_dir:
        save_dir_str = str(Path(save_dir) / datetime.now().strftime("%Y%m%d"))
    else:
        save_dir_str = str(save_dir) if save_dir else None

    # 记录配置信息
    logger.info("  解析目录: %s", parser_dir)
    logger.info("  数据库路径: %s", database_path)
    logger.info("  解析后删除源文件: %s", delete_source_file)
    logger.info("  备份目录(save_dir): %s", save_dir_str or "(未设置)")
    logger.info("  数据库不存在时创建: %s", create_if_not_exists)
    logger.info("  启用 WAL 模式: %s", use_wal_mode)
    logger.info("  文件排序: sort_by=%s, sort_order=%s", sort_by, sort_order)
    logger.info("  并发线程数: %d", thread_count)
    logger.info("-" * 60)

    # 步骤2: 数据库初始化
    logger.info("步骤2: 数据库初始化")

    try:
        database_path_str = initialize_database_and_table(
            logger=logger,
            database_path=database_path,
            create_if_not_exists=create_if_not_exists,
            use_wal_mode=use_wal_mode,
            busy_timeout_ms=parser_config.get("busy_timeout_ms", 30000),
        )
        logger.info("  数据库初始化成功，路径=%s", database_path_str)
    except RuntimeError as exc:
        logger.error("  数据库初始化失败: %s", str(exc))
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # 步骤3: 获取文件清单
    logger.info("步骤3: 获取文件清单")

    file_list = get_html_files(parser_dir)
    file_list = process_and_validate_file_list(
        file_list=file_list,
        logger=logger,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    if file_list is None:
        logger.error("  文件清单获取或验证失败")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    total_files_all = len(file_list)
    logger.info("  文件总数: %d", total_files_all)
    logger.info("-" * 60)

    # 步骤4: 任务分配
    logger.info("步骤4: 任务分配")

    file_list_str = [str(f) for f in file_list]
    tasks_ranges = split_tasks(total_files_all, thread_count, start_index=0)
    task_args: List[Tuple] = [
        (
            file_list_str,
            start,
            end,
            i + 1,
            database_path_str,
            delete_source_file,
            logger,
            save_dir_str,
            use_wal_mode,
            parser_config.get("busy_timeout_ms", 30000),
            i,
        )
        for i, (start, end) in enumerate(tasks_ranges)
    ]

    logger.info("  线程数: %d", thread_count)
    logger.info("  任务数: %d", len(tasks_ranges))
    logger.info("  任务分配:")
    for i, (start, end) in enumerate(tasks_ranges, 1):
        logger.info("    任务 %d: start_index=%d, end_index=%d", i, start, end)
    logger.info("-" * 60)

    # 步骤5: 并发执行解析任务
    logger.info("步骤5: 并发执行解析任务")

    remove_console_handlers(logger)
    executor = None
    total_processed = 0
    total_success = 0
    total_error = 0

    try:
        executor = ThreadPoolExecutor(max_workers=thread_count)
        future_to_args = {executor.submit(task, *args): args for args in task_args}
        logger.info("  开始执行解析任务...")
        logger.info("  启动 %d 个并发任务", len(future_to_args))

        for future in as_completed(future_to_args):
            try:
                res = future.result()
                processed = res.get("processed", 0)
                success = res.get("success", 0)
                error = res.get("error", 0)
                total_processed += processed
                total_success += success
                total_error += error
                logger.info(
                    "  任务执行完成: 处理=%d, 成功=%d, 失败=%d",
                    processed,
                    success,
                    error,
                )
            except Exception as e:
                logger.error("  任务异常: %s", e, exc_info=True)
    except KeyboardInterrupt:
        logger.warning("  收到用户中断（Ctrl+C）")
        if executor:
            executor.shutdown(wait=False)
        return {
            "ok": False,
            "total": total_files_all,
            "inserted": 0,
            "skipped": 0,
            "error": total_files_all,
        }
    except SystemExit:
        logger.warning("  收到系统退出信号")
        if executor:
            executor.shutdown(wait=False)
        return {
            "ok": False,
            "total": total_files_all,
            "inserted": 0,
            "skipped": 0,
            "error": total_files_all,
        }
    except Exception as e:
        logger.error("  解析异常: %s", e, exc_info=True)
        if executor:
            executor.shutdown(wait=False)
        raise
    finally:
        if executor:
            try:
                executor.shutdown(wait=True)
            except Exception:
                pass
        restore_handlers_from_config(logger, config, clear_all=False)
    logger.info("-" * 60)

    # 步骤6: 结果汇总和统计
    logger.info("步骤6: 结果汇总和统计")

    success_rate = (total_success / total_processed * 100) if total_processed > 0 else 0
    logger.info("  总文件数: %d", total_files_all)
    logger.info("  处理文件数: %d", total_processed)
    logger.info("  成功解析数: %d", total_success)
    logger.info("  失败解析数: %d", total_error)
    logger.info("  解析成功率: %.2f%%", success_rate)

    return {
        "ok": True,
        "total": total_files_all,
        "inserted": total_success,
        "skipped": 0,
        "error": total_error,
    }


def run(
    logger: Any,
    config: ConfigParser,
) -> Dict[str, Any]:
    """CDE 数据解析 run 入口函数

    协调整个数据解析流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行解析任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 获取任务名称
    task_name = config.get("parser", "name", fallback="数据解析")
    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    result = _run(logger, config)

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result
