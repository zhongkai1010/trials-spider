"""CFDI 数据抓取 run 模块

提供 run 入口及执行逻辑（由 common.worker.worker_run 统一调度）：
1. 加载配置和初始化
2. 执行抓取任务（药物和医疗器械）
3. 结果汇总和统计
"""

import logging
from configparser import ConfigParser
from typing import Any, Dict, Optional

from common.database import database_config_from_config
from common.worker import worker_run
from utils.config import load_scraper_config

from .task import task_drug, task_medical_device


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CFDI 数据抓取主流程。数据库由 main 中 run_with_database 初始化。"""
    # region 步骤1: 加载配置
    logger.info("步骤1: 加载配置")
    scraper_config = load_scraper_config(config, logger)
    database_config = database_config_from_config(config)
    logger.info("-" * 60)
    # endregion

    # region 步骤2: 执行药物数据抓取
    logger.info("步骤2: 执行药物数据抓取")
    drug_insert_count = 0
    drug_update_count = 0

    try:
        drug_insert_count, drug_update_count = task_drug(
            scraper_config=scraper_config,
            database_config=database_config,
            logger=logger,
        )
        logger.info("  药物数据抓取完成，插入=%d，更新=%d", drug_insert_count, drug_update_count)
    except Exception as e:
        logger.error("  药物数据抓取失败: %s", e, exc_info=True)
    logger.info("-" * 60)
    # endregion

    # region 步骤3: 执行医疗器械数据抓取
    logger.info("步骤3: 执行医疗器械数据抓取")
    medical_insert_count = 0
    medical_update_count = 0
    try:
        medical_insert_count, medical_update_count = task_medical_device(
            scraper_config=scraper_config,
            database_config=database_config,
            logger=logger,
        )
        logger.info(
            "  医疗器械数据抓取完成，插入=%d，更新=%d",
            medical_insert_count,
            medical_update_count,
        )
    except Exception as e:
        logger.error("  医疗器械数据抓取失败: %s", e, exc_info=True)
    logger.info("-" * 60)
    # endregion

    # region 步骤4: 结果汇总和统计
    logger.info("步骤4: 结果汇总和统计")
    total_insert = drug_insert_count + medical_insert_count
    total_update = drug_update_count + medical_update_count
    total_processed = total_insert + total_update
    logger.info("  总插入数: %d", total_insert)
    logger.info("  总更新数: %d", total_update)
    logger.info("  总处理数: %d", total_processed)
    # endregion

    return {
        "ok": True,
        "total": total_processed,
        "inserted": total_insert,
        "skipped": 0,
        "error": 0,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """CFDI 数据抓取 run 入口，供 worker_mian_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
