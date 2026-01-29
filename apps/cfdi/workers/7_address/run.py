"""CFDI 地址解析 run 模块

提供 run 入口及执行逻辑：
1. 加载配置和初始化
2. 数据库初始化
3. 读取待解析记录
4. 分解任务
5. 并发执行解析任务
6. 结果汇总和统计
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from contextlib import closing
from pathlib import Path
from typing import Any, Dict

from common.log import remove_console_handlers, restore_handlers_from_config
from common.sqlite import DatabaseConfig, SQLiteClient
from common.thread import split_tasks

from constants import APP_NAME
from database.institution import get_all_institutions_with_address
from utils.config import initialize_database_if_needed, load_address_config

from .task import task


def _run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 地址解析主流程

    执行流程：
    1. 加载配置和初始化
    2. 数据库初始化（如果 init_database=True）
    3. 读取待解析记录
    4. 分解任务
    5. 并发执行解析任务
    6. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    address_config = load_address_config(config, config_path)
    database_path = address_config.get("database_path")
    use_wal_mode = address_config.get("use_wal_mode", True)
    thread_count = address_config.get("thread_count", 1)
    busy_timeout_ms = address_config.get("busy_timeout_ms", 30000)

    if not database_path or not str(database_path).strip():
        logger.error("  数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 记录配置信息
    logger.info("  数据库路径: %s", database_path)
    logger.info("  启用 WAL 模式: %s", use_wal_mode)
    logger.info("  并发线程数: %d", thread_count)
    logger.info("-" * 60)

    # 步骤2: 数据库初始化（如果需要）
    logger.info("步骤2: 数据库初始化")
    database_path_resolved = initialize_database_if_needed(
        logger=logger,
        config=config,
        init_database=init_database,
        config_path=config_path,
    )

    if database_path_resolved is None:
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # 步骤3: 读取待解析记录
    logger.info("步骤3: 读取待解析记录")

    address_success = 0
    address_error = 0

    db_config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
        busy_timeout_ms=busy_timeout_ms,
    )
    with closing(SQLiteClient(str(database_path_resolved), db_config)) as db:
        rows = get_all_institutions_with_address(db)
    total_count = len(rows)

    if total_count == 0:
        logger.info("  没有需要处理的地址记录")
    else:
        logger.info("  地址记录读取完成，总数 = %d", total_count)
    logger.info("-" * 60)

    # 步骤4: 分解任务
    logger.info("步骤4: 分解任务")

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

    # 步骤5: 并发执行解析任务
    logger.info("步骤5: 并发执行解析任务")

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
                        str(database_path_resolved),
                        use_wal_mode,
                        busy_timeout_ms,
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
        worker_log_filename = config.get("address", "log_filename", fallback=None)
        if worker_log_filename is not None:
            worker_log_filename = worker_log_filename.strip() or None
        restore_handlers_from_config(
            logger,
            config,
            clear_all=False,
            log_filename_override=worker_log_filename,
        )
    logger.info("-" * 60)

    # 步骤6: 结果汇总和统计
    logger.info("步骤6: 结果汇总和统计")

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


def run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 地址解析 run 入口函数

    协调整个地址解析流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行地址解析任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True

    Returns:
        包含执行结果统计的字典
    """
    # 获取任务名称
    task_name = config.get("address", "name", fallback="地址解析")

    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    result = _run(logger, config, init_database)

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result
