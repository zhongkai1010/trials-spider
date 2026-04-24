"""无语言研究者名称清洗 run 模块。"""

from __future__ import annotations

import logging
from configparser import ConfigParser
from typing import Dict, Optional

from common.database import SQLiteClient
from common.worker import worker_run
from database.trials_investigator_names import (
    count_trials_investigator_names_by_category,
    update_trials_investigator_names_clean_name_by_category,
)
from utils.config import load_none_lang_cleansing_config
from utils.types import WorkerConfig

_CATEGORY_NONE_LANG = "none_lang"
_NA_VALUE = "N/A"


def _open_sqlite_client(worker_config: WorkerConfig) -> SQLiteClient:
    """按 worker 配置创建主库连接（各步骤独立使用）。"""
    return SQLiteClient(worker_config.database_path, worker_config)


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, int | bool]:
    """无语言研究者名称清洗主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    _ = section
    worker_config = load_none_lang_cleansing_config(config, logger)
    logger.info("  任务名称: %s", worker_config.name)
    logger.info("  主库路径: %s", worker_config.database_path)
    logger.info("-" * 60)

    # endregion

    total = 0
    updated = 0
    skipped = 0
    error = 0

    # region 步骤2: 查询 category = none_lang 的记录数

    logger.info(
        "步骤2: 查询 trials_investigator_names（category = %s）",
        _CATEGORY_NONE_LANG,
    )
    db_step2 = _open_sqlite_client(worker_config)
    try:
        total = count_trials_investigator_names_by_category(
            db_step2,
            category=_CATEGORY_NONE_LANG,
        )
        logger.info("  符合条件记录总数: %d", total)
    finally:
        db_step2.close()
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 批量更新 clean_name 为 N/A

    logger.info("步骤3: 批量更新 clean_name 为 %s", _NA_VALUE)
    db_step3 = _open_sqlite_client(worker_config)
    try:
        updated = update_trials_investigator_names_clean_name_by_category(
            db_step3,
            category=_CATEGORY_NONE_LANG,
            clean_name=_NA_VALUE,
        )
        skipped = max(total - updated, 0)
        logger.info("  实际更新条数: %d", updated)
        logger.info("  跳过条数: %d", skipped)
    except Exception as e:  # noqa: BLE001
        error = total
        logger.error("  批量更新失败: %s", e, exc_info=True)
    finally:
        db_step3.close()
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 汇总结果

    logger.info("步骤4: 汇总结果")
    logger.info("  步骤2 统计总数: %d", total)
    logger.info("  更新条数: %d", updated)
    logger.info("  跳过条数: %d", skipped)
    logger.info("  错误条数: %d", error)

    # endregion
    return {
        "ok": error == 0,
        "total": total,
        "inserted": 0,
        "updated": updated,
        "skipped": skipped,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """无语言研究者名称清洗 run 入口。"""
    return worker_run(section, config, run_func=_run, logger=logger)
