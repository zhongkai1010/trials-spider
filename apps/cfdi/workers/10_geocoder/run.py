"""CFDI 地理编码 run 模块

提供 run 入口及执行逻辑（由 common.worker.worker_run 统一调度）：
1. 加载配置和初始化
2. 读取待地理编码补全记录
3. 执行地理编码任务
4. 结果汇总和统计
"""

import logging
from configparser import ConfigParser
from contextlib import closing
from typing import Any, Dict, Optional

from common.database import SQLiteClient
from common.log import remove_console_handlers, restore_handlers_form_section
from common.worker import worker_run
from database.cfdi_institutions import get_institutions_without_city_or_district
from utils.config import load_geocoder_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CFDI 地理编码主流程。数据库可由 main 中 run_with_database 预先初始化。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        geocoder_config = load_geocoder_config(config, logger)
        logger.info("-" * 60)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # endregion

    # region 步骤2: 读取待地理编码补全记录

    logger.info("步骤2: 读取待地理编码补全记录")

    try:
        with closing(SQLiteClient(geocoder_config.database_path, geocoder_config)) as db:
            pending_rows = get_institutions_without_city_or_district(db)
    except Exception as e:
        logger.error("  读取待处理记录失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    pending_total = len(pending_rows)
    logger.info("  待地理编码补全记录总数: %d", pending_total)
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 执行地理编码任务

    logger.info("步骤3: 执行地理编码任务")

    geocoder_success = 0
    geocoder_error = 0

    if pending_total == 0:
        logger.info("  待处理数为 0，跳过执行")
        logger.info("-" * 60)
    else:
        remove_console_handlers(logger)

        try:
            geocoder_success, geocoder_error = task(geocoder_config, logger, pending_rows)
            logger.info("  地理编码任务完成，成功=%d，失败=%d", geocoder_success, geocoder_error)
        except Exception as e:
            logger.error("  地理编码任务失败: %s", e, exc_info=True)

        finally:
            restore_handlers_form_section(logger, config, section)
        logger.info("-" * 60)

    # endregion

    # region 步骤4: 结果汇总和统计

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

    # endregion


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """CFDI 地理编码 run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
