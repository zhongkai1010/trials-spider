"""采集区划信息 run 模块.

职责：加载配置、执行采集流程（具体逻辑可后续实现）、汇总结果。
"""

import logging
from configparser import ConfigParser
from typing import Any, Dict, Optional

from common.worker import worker_run
from utils.config import load_quhua_config


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """采集区划信息主流程（当前为空壳，仅加载配置并返回）。"""
    logger.info("步骤1: 加载配置和初始化")
    try:
        quhua_config = load_quhua_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    logger.info("步骤2: 执行采集（占位，未实现）")
    # TODO: 请求 quhua_config.web_url，下载数据至 quhua_config.download_dir
    total = 0
    inserted = 0
    skipped = 0
    error = 0
    logger.info("-" * 60)

    logger.info("步骤3: 结果汇总和统计")
    logger.info("  总处理条数: %d", total)
    logger.info("  成功: %d, 跳过: %d, 错误: %d", inserted, skipped, error)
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
    """run 入口，供 worker_mian_run / worker_main 调用."""
    return worker_run(section, config, run_func=_run, logger=logger)
