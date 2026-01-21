"""CDE 数据解析 run 模块

提供 run 入口及 ThreadPoolExecutor 并发逻辑：加载配置 -> 初始化数据库 -> 获取文件清单 -> 分配线程任务 -> 开启线程执行 -> 解析完成 -> 返回统计。
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

from configparser import ConfigParser
from concurrent.futures import ThreadPoolExecutor, as_completed

from common.log import remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks

from database.db import initialize_database_and_table
from utils.config import load_parser_config
from utils.file import (
    get_html_files,
    process_and_validate_file_list,
)

from .task import task


def _run(logger: logging.Logger, config: ConfigParser) -> Dict[str, Any]:
    """CDE 数据解析主流程：加载配置 -> 初始化数据库 -> 获取文件清单 -> 分配线程任务 -> 开启线程执行 -> 解析完成 -> 返回统计。"""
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

    if parser_dir is None or database_path is None:
        logger.error("步骤1失败: 解析目录或数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if delete_source_file and not (save_dir is not None and str(save_dir).strip()):
        logger.error("步骤1失败: 删除前备份目录(save_dir)必填")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if delete_source_file and save_dir:
        save_dir_str = str(Path(save_dir) / datetime.now().strftime("%Y%m%d"))
    else:
        save_dir_str = str(save_dir) if save_dir else None

    logger.info("步骤1: 加载配置")
    logger.info("  解析目录: %s", parser_dir)
    logger.info("  数据库路径: %s", database_path)
    logger.info("  解析后删除源文件: %s", delete_source_file)
    logger.info("  备份目录(save_dir): %s", save_dir_str or "(未设置)")
    logger.info("  数据库不存在时创建: %s", create_if_not_exists)
    logger.info("  启用 WAL 模式: %s", use_wal_mode)
    logger.info("  文件排序: sort_by=%s, sort_order=%s", sort_by, sort_order)
    logger.info("  并发线程数: %d", thread_count)

    try:
        database_path_str = initialize_database_and_table(
            logger=logger,
            database_path=database_path,
            create_if_not_exists=create_if_not_exists,
            use_wal_mode=use_wal_mode,
        )
        logger.info("步骤2: 初始化数据库，数据库路径=%s", database_path_str)
    except RuntimeError as exc:
        logger.error("步骤2失败: %s", str(exc))
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    file_list = get_html_files(parser_dir)
    file_list = process_and_validate_file_list(
        file_list=file_list,
        logger=logger,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    if file_list is None:
        logger.error("步骤3失败: 文件清单获取或验证失败")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    total_files_all = len(file_list)
    logger.info("步骤3: 获取文件清单，文件总数=%d", total_files_all)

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
            i,
        )
        for i, (start, end) in enumerate(tasks_ranges)
    ]
    logger.info(
        "步骤4: 分配线程任务，线程数=%d，任务数=%d",
        thread_count,
        len(tasks_ranges),
    )

    remove_console_handlers(logger)
    executor = None
    total_processed = 0
    total_success = 0
    total_error = 0

    try:
        executor = ThreadPoolExecutor(max_workers=thread_count)
        future_to_args = {
            executor.submit(task, *args): args for args in task_args
        }
        logger.info("步骤5: 开启线程执行")
        for future in as_completed(future_to_args):
            try:
                res = future.result()
                total_processed += res["processed"]
                total_success += res["success"]
                total_error += res["error"]
            except Exception as e:
                logger.error("任务异常: %s", e, exc_info=True)
    except KeyboardInterrupt:
        logger.warning("收到用户中断（Ctrl+C）")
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
        logger.error("解析异常: %s", e, exc_info=True)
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

    logger.info(
        "步骤6: 解析完成，处理=%d/%d，成功=%d，失败=%d",
        total_processed,
        total_files_all,
        total_success,
        total_error,
    )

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
    """CDE 数据解析 run：加载配置 -> 初始化数据库 -> 获取文件清单 -> 分配线程任务 -> 开启线程执行 -> 解析完成 -> 返回统计。"""
    return _run(logger, config)
