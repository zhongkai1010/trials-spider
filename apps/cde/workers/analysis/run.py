"""CDE 机构提取 run 模块

提供 run 入口及 ThreadPoolExecutor 并发逻辑：加载配置 -> 初始化数据库 -> 统计 is_analyzed=0 ->
按 thread_count 分配任务范围 -> 各线程从 cde_trials 提取机构写入 cde_trials_institutions -> 返回统计。
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Tuple

from configparser import ConfigParser
from concurrent.futures import ThreadPoolExecutor, as_completed

from common.log import remove_console_handlers, restore_handlers_from_config
from common.sqlite import SQLiteClient, DatabaseConfig
from common.thread import split_tasks

from database.db import initialize_database_and_table
from database.trials import count_cde_trials_is_analyzed
from utils.config import load_analysis_config

from .task import task


def _run(logger: logging.Logger, config: ConfigParser) -> Dict[str, Any]:
    """CDE 机构提取主流程：加载配置 -> 初始化数据库 -> 统计 is_analyzed=0 -> 分配任务 -> 执行 -> 返回统计。"""
    cfg = load_analysis_config(config)
    database_path = cfg.get("database_path")
    create_if_not_exists = cfg.get("create_if_not_exists", True)
    use_wal_mode = cfg.get("use_wal_mode", True)
    thread_count = int(cfg.get("thread_count") or 1)
    if thread_count < 1:
        thread_count = 1

    if database_path is None or not str(database_path).strip():
        logger.error("步骤1失败: 数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("步骤1: 加载配置")
    logger.info("  数据库路径: %s", database_path)
    logger.info("  数据库不存在时创建: %s", create_if_not_exists)
    logger.info("  启用 WAL 模式: %s", use_wal_mode)
    logger.info("  并发线程数: %d", thread_count)

    try:
        database_path_str = initialize_database_and_table(
            logger=logger,
            database_path=Path(database_path),
            create_if_not_exists=create_if_not_exists,
            use_wal_mode=use_wal_mode,
        )
        logger.info("步骤2: 初始化数据库，数据库路径=%s", database_path_str)
    except RuntimeError as exc:
        logger.error("步骤2失败: %s", str(exc))
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    db_config = DatabaseConfig(use_wal_mode=use_wal_mode, create_if_not_exists=False)
    db = SQLiteClient(database_path_str, db_config)
    try:
        total_count = count_cde_trials_is_analyzed(db)
    finally:
        db.close()

    if total_count <= 0:
        logger.info("步骤3: 无 is_analyzed=0 的记录，跳过")
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("步骤3: 统计 is_analyzed=0，总数=%d", total_count)

    task_ranges = split_tasks(total_count, thread_count, start_index=0)
    task_args: List[Tuple] = [
        (
            start,
            end,
            i + 1,
            database_path_str,
            logger,
            use_wal_mode,
            i,
        )
        for i, (start, end) in enumerate(task_ranges)
    ]
    logger.info(
        "步骤4: 分配任务，线程数=%d，任务数=%d",
        thread_count,
        len(task_ranges),
    )

    remove_console_handlers(logger)
    executor = None
    total_success = 0
    total_error = 0

    try:
        executor = ThreadPoolExecutor(max_workers=thread_count)
        future_to_args = {executor.submit(task, *args): args for args in task_args}
        logger.info("步骤5: 开启线程执行")
        for future in as_completed(future_to_args):
            try:
                res = future.result()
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
            "total": total_count,
            "inserted": 0,
            "skipped": 0,
            "error": total_count,
        }
    except SystemExit:
        if executor:
            executor.shutdown(wait=False)
        return {
            "ok": False,
            "total": total_count,
            "inserted": 0,
            "skipped": 0,
            "error": total_count,
        }
    except Exception as e:
        logger.error("机构提取异常: %s", e, exc_info=True)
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
        "步骤6: 机构提取完成，处理总数=%d，成功=%d，失败=%d",
        total_count,
        total_success,
        total_error,
    )

    return {
        "ok": True,
        "total": total_count,
        "inserted": total_success,
        "skipped": 0,
        "error": total_error,
    }


def run(logger: Any, config: ConfigParser) -> Dict[str, Any]:
    """CDE 机构提取 run：加载配置 -> 初始化数据库 -> 统计 is_analyzed=0 -> 分配任务 -> 执行 -> 返回统计。"""
    return _run(logger, config)
