"""CFDI 地理编码 run 模块

提供 run 入口及执行逻辑（由 common.worker.worker_run 统一调度）：
1. 加载配置和初始化
2. 执行地理编码任务
3. 结果汇总和统计
"""

import logging
from configparser import ConfigParser
from dataclasses import replace
from typing import Any, Dict, Optional

from common.database import database_config_from_config
from common.log import get_log_config_from_config, remove_console_handlers, restore_handlers_from_config
from common.worker import worker_run
from utils.config import load_geocoder_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CFDI 地理编码主流程。数据库可由 main 中 run_with_database 预先初始化。"""
    # region 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    geocoder_config = load_geocoder_config(config, logger)
    database_config = database_config_from_config(config)
    logger.info("-" * 60)
    # endregion

    # region 步骤2: 执行地理编码任务
    logger.info("步骤2: 执行地理编码任务")

    remove_console_handlers(logger)

    geocoder_success = 0
    geocoder_error = 0

    try:
        geocoder_success, geocoder_error = task(
            geocoder_config=geocoder_config,
            database_config=database_config,
            logger=logger,
        )
        logger.info("  地理编码任务完成，成功=%d，失败=%d", geocoder_success, geocoder_error)
    except Exception as e:
        logger.error("  地理编码任务失败: %s", e, exc_info=True)

    finally:
        worker_log_filename = (geocoder_config.log_filename or "").strip() or None
        log_config = get_log_config_from_config(config, section=section)
        if worker_log_filename is not None:
            log_config = replace(log_config, log_filename=worker_log_filename)
        log_config = replace(log_config, clear_all=False)
        restore_handlers_from_config(logger, log_config)
    logger.info("-" * 60)
    # endregion

    # region 步骤3: 结果汇总和统计
    logger.info("步骤3: 结果汇总和统计")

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
    # endregion


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """CFDI 地理编码 run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
