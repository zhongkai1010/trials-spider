"""CFDI 注销记录检测 run 模块

提供 run 入口及执行逻辑：
1. 加载配置和初始化
2. 数据库初始化
3. 获取比较目录的子目录
4. 执行注销记录检测任务
5. 结果汇总和统计
"""

import logging
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict

from constants import APP_NAME
from database.db import initialize_database_and_table

from common.log import remove_console_handlers, restore_handlers_from_config

from .task import task_unregister


def _run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 注销记录检测主流程

    执行流程：
    1. 加载配置和初始化
    2. 数据库初始化（如果 init_database=True）
    3. 获取比较目录的子目录
    4. 执行注销记录检测任务
    5. 结果汇总和统计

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

    # 从 unregister 配置读取比较目录
    compare_dir_str = config.get("unregister", "compare_dir", fallback="").strip()

    if not database_path_str:
        logger.error("  数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if not compare_dir_str:
        logger.error("  比较目录不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 转换为 Path 对象
    compare_dir = Path(compare_dir_str)

    # 检查比较目录是否存在
    if not compare_dir.exists():
        logger.error("  比较目录不存在: %s", compare_dir)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if not compare_dir.is_dir():
        logger.error("  比较目录不是目录: %s", compare_dir)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 记录配置信息
    logger.info("  数据库路径: %s", database_path_str)
    logger.info("  启用 WAL 模式: %s", use_wal_mode)
    logger.info("  比较目录: %s", compare_dir)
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

    # 步骤3: 获取比较目录的所有子目录，按文件名排序，取最新的
    logger.info("步骤3: 获取比较目录的子目录")
    subdirs = [d for d in compare_dir.iterdir() if d.is_dir()]

    if len(subdirs) == 0:
        logger.error("  比较目录下没有子目录: %s", compare_dir)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 按文件名排序（升序，文件名大的在后面，最新的应该是最后一个）
    subdirs.sort(key=lambda x: x.name)
    latest_subdir = subdirs[-1]

    logger.info("  找到 %d 个子目录，最新子目录: %s", len(subdirs), latest_subdir.name)
    logger.info("  将在最新子目录中查找文件: %s", latest_subdir)
    logger.info("-" * 60)

    # 步骤4: 执行注销记录检测任务
    logger.info("步骤4: 执行注销记录检测任务")

    remove_console_handlers(logger)

    unregister_success = 0
    unregister_error = 0

    try:
        unregister_success, unregister_error = task_unregister(
            database_path=str(database_path_resolved),
            latest_subdir=latest_subdir,
            use_wal_mode=use_wal_mode,
            logger=logger,
        )
        logger.info(
            "  注销记录检测任务完成，成功=%d，失败=%d",
            unregister_success,
            unregister_error,
        )
    except Exception as e:
        logger.error("  注销记录检测任务失败: %s", e, exc_info=True)

    finally:
        restore_handlers_from_config(logger, config, clear_all=False)
    logger.info("-" * 60)

    # 步骤5: 结果汇总和统计
    logger.info("步骤5: 结果汇总和统计")

    total_processed = unregister_success + unregister_error

    logger.info("  注销记录检测任务: 成功=%d，失败=%d", unregister_success, unregister_error)
    logger.info("  总处理数: %d", total_processed)
    logger.info(
        "  总成功率: %.2f%%",
        (unregister_success / total_processed * 100) if total_processed > 0 else 0,
    )

    return {
        "ok": True,
        "total": total_processed,
        "inserted": unregister_success,
        "skipped": 0,
        "error": unregister_error,
    }


def run(logger: Any, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 注销记录检测 run 入口函数

    协调整个注销记录检测流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行注销记录检测任务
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
    task_name = config.get("unregister", "name", fallback="注销记录检测")

    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    result = _run(logger, config, init_database)

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result
