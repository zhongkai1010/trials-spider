"""CFDI 数据解析 run 模块

提供 run 入口及执行逻辑：
1. 加载配置和初始化
2. 数据库初始化
3. 执行解析任务
4. 结果汇总和统计
"""

import logging
from configparser import ConfigParser
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

from common.log import remove_console_handlers, restore_handlers_from_config

from constants import APP_NAME
from database.db import initialize_database_and_table
from utils.config import load_parser_config

from .task import task


def _run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 数据解析主流程

    执行流程：
    1. 加载配置和初始化
    2. 数据库初始化（如果 init_database=True）
    3. 执行解析任务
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

    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    parser_config = load_parser_config(config, config_path)
    html_dir = parser_config.get("html_dir")
    database_path = parser_config.get("database_path")
    delete_source_file = parser_config.get("delete_file")
    save_dir = parser_config.get("save_dir")
    use_wal_mode = parser_config.get("use_wal_mode", True)

    # 验证配置
    if html_dir is None or database_path is None:
        logger.error("  HTML目录或数据库路径不能为空")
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
    logger.info("  HTML目录: %s", html_dir)
    logger.info("  数据库路径: %s", database_path)
    logger.info("  解析后删除源文件: %s", delete_source_file)
    logger.info("  备份目录(save_dir): %s", save_dir_str or "(未设置)")
    logger.info("  启用 WAL 模式: %s", use_wal_mode)
    logger.info("-" * 60)

    # 步骤2: 数据库初始化（如果需要）
    logger.info("步骤2: 数据库初始化")
    if init_database:
        try:
            database_path_str = initialize_database_and_table(
                logger=logger,
                database_path=database_path,
                create_if_not_exists=True,
                use_wal_mode=bool(use_wal_mode) if use_wal_mode is not None else True,
                busy_timeout_ms=parser_config.get("busy_timeout_ms", 30000),
            )
            logger.info("  数据库初始化成功，路径=%s", database_path_str)
        except RuntimeError as exc:
            logger.error("  数据库初始化失败: %s", str(exc))
            return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    else:
        database_path_str = str(database_path)
        logger.info("  跳过数据库初始化")
    logger.info("-" * 60)

    # 步骤3: 执行解析任务
    logger.info("步骤3: 执行解析任务")

    remove_console_handlers(logger)

    parser_success = 0
    parser_error = 0

    try:
        parser_success, parser_error = task(
            html_dir=html_dir,
            database_path=str(database_path),
            save_dir=Path(save_dir_str) if save_dir_str else None,
            delete_file_flag=bool(delete_source_file)
            if delete_source_file is not None
            else True,
            use_wal_mode=bool(use_wal_mode) if use_wal_mode is not None else True,
            logger=logger,
            busy_timeout_ms=parser_config.get("busy_timeout_ms", 30000),
        )
        logger.info("  解析任务完成，成功=%d，失败=%d", parser_success, parser_error)
    except Exception as e:
        logger.error("  解析任务失败: %s", e, exc_info=True)

    finally:
        restore_handlers_from_config(logger, config, clear_all=False)
    logger.info("-" * 60)

    # 步骤4: 结果汇总和统计
    logger.info("步骤4: 结果汇总和统计")

    total_processed = parser_success + parser_error

    logger.info("  解析任务: 成功=%d，失败=%d", parser_success, parser_error)
    logger.info("  总处理数: %d", total_processed)
    logger.info(
        "  总成功率: %.2f%%",
        (parser_success / total_processed * 100) if total_processed > 0 else 0,
    )

    return {
        "ok": True,
        "total": total_processed,
        "inserted": parser_success,
        "skipped": 0,
        "error": parser_error,
    }


def run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 数据解析 run 入口函数

    协调整个数据解析流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行解析任务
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
    task_name = config.get("parser", "name", fallback="数据解析")
    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    result = _run(logger, config, init_database)

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result
