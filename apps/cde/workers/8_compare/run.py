"""CDE 数据比较 run 模块

提供 run 入口及 ThreadPoolExecutor 并发逻辑：
1. 加载配置和初始化
2. 数据库初始化
3. 统计需要比较的记录
4. 任务分配
5. 并发执行比较任务
6. 结果汇总和统计

该模块负责协调整个数据比较流程，包括配置加载、任务分配和结果统计。
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, List, Tuple

from constants import APP_NAME
from database.db import initialize_database_and_table

from common.log import remove_console_handlers, restore_handlers_from_config
from common.sqlite import DatabaseConfig, SQLiteClient
from common.thread import split_tasks
from utils.config import load_compare_config

from .task import task


def _run(logger: logging.Logger, config: ConfigParser) -> Dict[str, Any]:
    """CDE 数据比较主流程

    执行流程：
    1. 加载配置和初始化
    2. 数据库初始化
    3. 统计需要比较的记录
    4. 任务分配
    5. 并发执行比较任务
    6. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    cfg = load_compare_config(config)
    database_path = cfg.get("database_path")
    create_if_not_exists = cfg.get("create_if_not_exists", True)
    use_wal_mode = cfg.get("use_wal_mode", True)
    thread_count = int(cfg.get("thread_count") or 1)
    if thread_count < 1:
        thread_count = 1

    # 验证配置
    if database_path is None or not str(database_path).strip():
        logger.error("  数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 记录配置信息
    logger.info("  数据库路径: %s", database_path)
    logger.info("  数据库不存在时创建: %s", create_if_not_exists)
    logger.info("  启用 WAL 模式: %s", use_wal_mode)
    logger.info("  并发线程数: %d", thread_count)
    logger.info("-" * 60)

    # 步骤2: 数据库初始化
    logger.info("步骤2: 数据库初始化")

    try:
        database_path_str = initialize_database_and_table(
            logger=logger,
            database_path=Path(database_path),
            create_if_not_exists=create_if_not_exists,
            use_wal_mode=use_wal_mode,
            busy_timeout_ms=cfg.get("busy_timeout_ms", 30000),
        )
        logger.info("  数据库初始化成功，路径=%s", database_path_str)
    except RuntimeError as exc:
        logger.error("  数据库初始化失败: %s", str(exc))
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # 步骤3: 统计需要比较的记录
    logger.info("步骤3: 统计需要比较的记录")

    # 统计需要比较的记录数
    # 这里需要根据具体的比较逻辑来实现，暂时使用一个占位的统计方法
    total_count = 0
    db_config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
        busy_timeout_ms=cfg.get("busy_timeout_ms", 30000),
    )
    db = SQLiteClient(database_path_str, db_config)
    try:
        # 这里应该调用一个统计需要比较记录的函数
        # 例如：total_count = count_cde_trials_to_compare(db)
        # 暂时设置为 0，需要根据实际需求实现
        total_count = 0
    finally:
        db.close()

    if total_count <= 0:
        logger.info("  无需要比较的记录，跳过")
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("  需要比较的记录总数: %d", total_count)
    logger.info("-" * 60)

    # 步骤4: 任务分配
    logger.info("步骤4: 任务分配")

    task_ranges = split_tasks(total_count, thread_count, start_index=0)
    task_args: List[Tuple] = [
        (
            start,
            end,
            i + 1,
            database_path_str,
            logger,
            use_wal_mode,
            cfg.get("busy_timeout_ms", 30000),
            i,
        )
        for i, (start, end) in enumerate(task_ranges)
    ]

    logger.info("  线程数: %d", thread_count)
    logger.info("  任务数: %d", len(task_ranges))
    logger.info("  任务分配:")
    for i, (start, end) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: start_index=%d, end_index=%d", i, start, end)
    logger.info("-" * 60)

    # 步骤5: 并发执行比较任务
    logger.info("步骤5: 并发执行比较任务")

    remove_console_handlers(logger)
    executor = None
    total_success = 0
    total_error = 0

    try:
        executor = ThreadPoolExecutor(max_workers=thread_count)
        future_to_args = {executor.submit(task, *args): args for args in task_args}
        logger.info("  开始执行比较任务...")
        logger.info("  启动 %d 个并发任务", len(future_to_args))

        for future in as_completed(future_to_args):
            try:
                res = future.result()
                success = res.get("success", 0)
                error = res.get("error", 0)
                total_success += success
                total_error += error
                logger.info("  任务执行完成: 成功=%d, 失败=%d", success, error)
            except Exception as e:
                logger.error("  任务异常: %s", e, exc_info=True)
    except KeyboardInterrupt:
        logger.warning("  收到用户中断（Ctrl+C）")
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
        logger.warning("  收到系统退出信号")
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
        logger.error("  数据比较异常: %s", e, exc_info=True)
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

    success_rate = (total_success / total_count * 100) if total_count > 0 else 0
    logger.info("  处理总数: %d", total_count)
    logger.info("  成功比较: %d", total_success)
    logger.info("  比较失败: %d", total_error)
    logger.info("  比较成功率: %.2f%%", success_rate)

    return {
        "ok": True,
        "total": total_count,
        "inserted": total_success,
        "skipped": 0,
        "error": total_error,
    }


def run(logger: Any, config: ConfigParser) -> Dict[str, Any]:
    """CDE 数据比较 run 入口函数

    协调整个数据比较流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行数据比较任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 获取任务名称
    task_name = config.get("compare", "name", fallback="数据比较")
    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    result = _run(logger, config)

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result
