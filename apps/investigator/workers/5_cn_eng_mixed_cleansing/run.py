"""中英混合研究者名称清洗 run 模块。"""

from __future__ import annotations

import logging
from configparser import ConfigParser
from typing import Dict, Optional

from common.worker import worker_run
from utils.config import load_cn_eng_mixed_cleansing_config


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, int | bool]:
    """中英混合研究者名称清洗主流程（基础结构）。"""
    logger.info("步骤1: 加载配置和初始化")
    _ = section
    worker_config = load_cn_eng_mixed_cleansing_config(config, logger)
    logger.info("  任务名称: %s", worker_config.name)
    logger.info("  并发线程数: %d", worker_config.thread_count)
    logger.info("  当前为基础结构，后续补充业务逻辑")
    return {"ok": True, "total": 0, "inserted": 0, "updated": 0, "skipped": 0, "error": 0}


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """中英混合研究者名称清洗 run 入口。"""
    return worker_run(section, config, run_func=_run, logger=logger)
