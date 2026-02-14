"""国家/区划代码 run 模块.

职责：加载配置、占位流程（可后续扩展写入或同步逻辑）。
"""

import logging
from configparser import ConfigParser
from typing import Any, Dict, Optional

from common.worker import worker_run
from utils.config import load_country_code_config


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """国家/区划代码主流程（当前为占位，仅加载配置并返回）。"""
    logger.info("步骤1: 加载配置和初始化")
    try:
        load_country_code_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    logger.info("步骤2: 执行国家/区划代码任务（占位，未实现）")
    total = 0
    inserted = 0
    skipped = 0
    error = 0
    logger.info("-" * 60)

    logger.info("步骤3: 结果汇总")
    logger.info("  总处理条数: %d, 成功: %d, 跳过: %d, 错误: %d", total, inserted, skipped, error)
    logger.info("-" * 60)

    return {
        "ok": error == 0,
        "total": total,
        "inserted": inserted,
        "skipped": skipped,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """run 入口, 供 worker_mian_run / worker_main 调用."""
    return worker_run(section, config, run_func=_run, logger=logger)
