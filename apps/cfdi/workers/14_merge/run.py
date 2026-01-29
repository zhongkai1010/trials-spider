"""CFDI 文件合并 run 模块

提供 run 入口及执行逻辑：
1. 加载配置和初始化
2. 执行文件合并任务
3. 结果汇总和统计
"""

import logging
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict

from common.log import remove_console_handlers, restore_handlers_from_config

from constants import APP_NAME

from .task import task


def _run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 文件合并主流程

    执行流程：
    1. 加载配置和初始化
    2. 执行文件合并任务
    3. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True（此 worker 不使用数据库）

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    # 从 merge 配置读取合并目录和目标目录
    merge_dir_str = config.get("merge", "merge_dir", fallback="").strip()
    target_dir_str = config.get("merge", "target_dir", fallback="").strip()

    if not merge_dir_str:
        logger.error("  合并目录不能为空")
        return {"ok": False, "total": 0, "copied": 0, "skipped": 0, "error": 0}

    if not target_dir_str:
        logger.error("  目标目录不能为空")
        return {"ok": False, "total": 0, "copied": 0, "skipped": 0, "error": 0}

    # 转换为 Path 对象
    merge_dir = Path(merge_dir_str)
    target_dir = Path(target_dir_str)

    # 检查合并目录是否存在
    if not merge_dir.exists():
        logger.error("  合并目录不存在: %s", merge_dir)
        return {"ok": False, "total": 0, "copied": 0, "skipped": 0, "error": 0}

    if not merge_dir.is_dir():
        logger.error("  合并目录不是目录: %s", merge_dir)
        return {"ok": False, "total": 0, "copied": 0, "skipped": 0, "error": 0}

    # 创建目标目录（如果不存在）
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        logger.info("  目标目录已准备: %s", target_dir)
    except Exception as e:
        logger.error("  无法创建目标目录: %s, error=%s", target_dir, e)
        return {"ok": False, "total": 0, "copied": 0, "skipped": 0, "error": 0}

    # 记录配置信息
    logger.info("  合并目录: %s", merge_dir)
    logger.info("  目标目录: %s", target_dir)
    logger.info("-" * 60)

    # 步骤2: 执行文件合并任务
    logger.info("步骤2: 执行文件合并任务")

    remove_console_handlers(logger)

    merge_success = 0
    merge_error = 0

    try:
        merge_success, merge_error = task(
            merge_dir=merge_dir,
            target_dir=target_dir,
            logger=logger,
        )
        logger.info("  文件合并任务完成，成功=%d，失败=%d", merge_success, merge_error)
    except Exception as e:
        logger.error("  文件合并任务失败: %s", e, exc_info=True)

    finally:
        # 恢复控制台 / 文件 handler 时，继续使用 merge 节点里的 log_filename
        worker_log_filename = config.get("merge", "log_filename", fallback=None)
        if worker_log_filename is not None:
            worker_log_filename = worker_log_filename.strip() or None
        restore_handlers_from_config(
            logger,
            config,
            clear_all=False,
            log_filename_override=worker_log_filename,
        )
    logger.info("-" * 60)

    # 步骤3: 结果汇总和统计
    logger.info("步骤3: 结果汇总和统计")

    total_processed = merge_success + merge_error

    logger.info("  文件合并任务: 成功=%d，失败=%d", merge_success, merge_error)
    logger.info("  总处理数: %d", total_processed)
    logger.info(
        "  总成功率: %.2f%%",
        (merge_success / total_processed * 100) if total_processed > 0 else 0,
    )

    return {
        "ok": True,
        "total": total_processed,
        "copied": merge_success,
        "skipped": 0,
        "error": merge_error,
    }


def run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 文件合并 run 入口函数

    协调整个文件合并流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行文件合并任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True（此 worker 不使用数据库）

    Returns:
        包含执行结果统计的字典
    """
    # 获取任务名称
    task_name = config.get("merge", "name", fallback="文件合并")

    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    result = _run(logger, config, init_database)

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result
