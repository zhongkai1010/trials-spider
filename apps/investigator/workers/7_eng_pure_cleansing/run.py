"""纯英文研究者名称清洗 run 模块。"""

from __future__ import annotations

import logging
from configparser import ConfigParser
from typing import Dict, Optional

from common.database import SQLiteClient
from common.worker import worker_run
from database.trials_investigator_names import count_trials_investigator_names_by_category
from utils.config import load_eng_pure_cleansing_config
from utils.types import WorkerConfig

_CATEGORY_ENG_PURE = "eng_pure"


def _open_sqlite_client(worker_config: WorkerConfig) -> SQLiteClient:
    """按 worker 配置创建主库连接。"""
    return SQLiteClient(worker_config.database_path, worker_config)


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, int | bool]:
    """纯英文研究者名称清洗主流程（仅统计数量）。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    _ = section
    worker_config = load_eng_pure_cleansing_config(config, logger)
    logger.info("  任务名称: %s", worker_config.name)
    logger.info("  主库路径: %s", worker_config.database_path)
    logger.info("-" * 60)

    # endregion

    total = 0

    # region 步骤2: 查询 category = eng_pure 的记录数

    logger.info(
        "步骤2: 查询 trials_investigator_names（category = %s）",
        _CATEGORY_ENG_PURE,
    )
    db = _open_sqlite_client(worker_config)
    try:
        total = count_trials_investigator_names_by_category(
            db,
            category=_CATEGORY_ENG_PURE,
        )
        logger.info("  符合条件记录总数: %d", total)
    finally:
        db.close()
    logger.info("-" * 60)

    # endregion

    return {
        "ok": True,
        "total": total,
        "inserted": 0,
        "updated": 0,
        "skipped": total,
        "error": 0,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """纯英文研究者名称清洗 run 入口。"""
    return worker_run(section, config, run_func=_run, logger=logger)
