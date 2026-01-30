"""CFDI 文件合并 run 模块

提供 run 入口及执行逻辑（由 common.worker.worker_run 统一调度）：
1. 加载配置和初始化
2. 执行文件合并任务
3. 结果汇总和统计
"""

import logging
from configparser import ConfigParser
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, Optional

from common.log import get_log_config_from_config, remove_console_handlers, restore_handlers_from_config
from common.worker import worker_run
from utils.config import load_merge_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CFDI 文件合并主流程（此 worker 不使用数据库）。"""
    # region 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    merge_config = load_merge_config(config, config_path, logger)

    merge_dir = merge_config.merge_dir
    target_dir = merge_config.target_dir

    if not str(merge_dir).strip():
        logger.error("  合并目录不能为空")
        return {"ok": False, "total": 0, "copied": 0, "skipped": 0, "error": 0}

    if not str(target_dir).strip():
        logger.error("  目标目录不能为空")
        return {"ok": False, "total": 0, "copied": 0, "skipped": 0, "error": 0}

    # 检查合并目录是否存在
    if not merge_dir.exists():
        logger.error("  合并目录不存在: %s", merge_dir)
        return {"ok": False, "total": 0, "copied": 0, "skipped": 0, "error": 0}

    if not merge_dir.is_dir():
        logger.error("  合并目录不是目录: %s", merge_dir)
        return {"ok": False, "total": 0, "copied": 0, "skipped": 0, "error": 0}

    try:
        target_dir.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        logger.error("  无法创建目标目录: %s, error=%s", target_dir, e)
        return {"ok": False, "total": 0, "copied": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)
    # endregion

    # region 步骤2: 执行文件合并任务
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
        worker_log_filename = merge_config.log_filename.strip() or None
        log_config = get_log_config_from_config(config, section=section)
        if worker_log_filename is not None:
            log_config = replace(log_config, log_filename=worker_log_filename)
        log_config = replace(log_config, clear_all=False)
        restore_handlers_from_config(logger, log_config)
    logger.info("-" * 60)
    # endregion

    # region 步骤3: 结果汇总和统计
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
    # endregion


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """CFDI 文件合并 run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
