"""CFDI 地理编码 run 模块

提供 run 入口及执行逻辑：
1. 加载配置和初始化
2. 数据库初始化
3. 执行地理编码任务
4. 结果汇总和统计
"""

import logging
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict

from constants import APP_NAME
from database.db import initialize_database_and_table

from common.log import remove_console_handlers, restore_handlers_from_config

from .task import task_geocoder


def _run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 地理编码主流程

    执行流程：
    1. 加载配置和初始化
    2. 数据库初始化（如果 init_database=True）
    3. 执行地理编码任务
    4. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    # 从配置读取数据库路径和 WAL 模式
    database_path_str = config.get("database", "database_path", fallback="").strip()
    create_if_not_exists = config.getboolean("database", "create_if_not_exists", fallback=True)
    use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
    request_delay = config.getfloat("geocoder", "request_delay", fallback=0.1)

    if not database_path_str:
        logger.error("  数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 记录配置信息
    logger.info("  数据库路径: %s", database_path_str)
    logger.info("  启用 WAL 模式: %s", use_wal_mode)
    logger.info("  请求延迟: %.2f 秒", request_delay)
    logger.info("-" * 60)

    # 步骤2: 数据库初始化（如果需要）
    logger.info("步骤2: 数据库初始化")
    if init_database:
        try:
            database_path_resolved = initialize_database_and_table(
                logger=logger,
                database_path=Path(database_path_str),
                create_if_not_exists=create_if_not_exists,
                use_wal_mode=use_wal_mode,
            )
            logger.info("  数据库初始化成功，路径=%s", database_path_resolved)
        except RuntimeError as exc:
            logger.error("  数据库初始化失败: %s", str(exc))
            return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    else:
        database_path_resolved = database_path_str
        logger.info("  跳过数据库初始化")
    logger.info("-" * 60)

    # 步骤3: 执行地理编码任务
    logger.info("步骤3: 执行地理编码任务")

    remove_console_handlers(logger)

    geocoder_success = 0
    geocoder_error = 0

    try:
        geocoder_success, geocoder_error = task_geocoder(
            database_path=str(database_path_resolved),
            use_wal_mode=use_wal_mode,
            logger=logger,
            request_delay=request_delay,
        )
        logger.info("  地理编码任务完成，成功=%d，失败=%d", geocoder_success, geocoder_error)
    except Exception as e:
        logger.error("  地理编码任务失败: %s", e, exc_info=True)

    finally:
        restore_handlers_from_config(logger, config, clear_all=False)
    logger.info("-" * 60)

    # 步骤4: 结果汇总和统计
    logger.info("步骤4: 结果汇总和统计")

    total_processed = geocoder_success + geocoder_error

    logger.info("  地理编码任务: 成功=%d，失败=%d", geocoder_success, geocoder_error)
    logger.info("  总处理数: %d", total_processed)
    logger.info(
        "  总成功率: %.2f%%",
        (geocoder_success / total_processed * 100) if total_processed > 0 else 0,
    )

    return {
        "ok": True,
        "total": total_processed,
        "inserted": geocoder_success,
        "skipped": 0,
        "error": geocoder_error,
    }


def run(logger: Any, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 地理编码 run 入口函数

    协调整个地理编码流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行地理编码任务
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
    task_name = config.get("geocoder", "name", fallback="地理编码")

    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    result = _run(logger, config, init_database)

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result
