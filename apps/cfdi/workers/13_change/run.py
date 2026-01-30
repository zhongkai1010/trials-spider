"""CFDI 机构变更比较 run 模块

提供 run 入口及执行逻辑（由 common.worker.worker_run 统一调度）：
1. 加载配置（比较目录、数据库）
2. 读取已比较记录配置（compared_file）
3. 按日期子目录两两比较 HTML，有差异则 upsert 到 cfdi_institution_changes
4. 结果汇总
"""

import logging
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, Optional

from common.database import database_config_from_config
from common.worker import worker_run
from utils.config import load_change_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """机构变更比较主流程。数据库可由 main 中 run_with_database 预先初始化。"""
    # region 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    change_config = load_change_config(config, config_path, logger)
    database_config = database_config_from_config(config)

    compare_dir = change_config.compare_dir
    logger.info("-" * 60)
    # endregion

    # region 步骤2: 读取已比较记录配置
    logger.info("步骤2: 读取已比较记录配置")
    if change_config.compared_file.strip():
        compared_path = compare_dir / change_config.compared_file.strip()
        logger.info("  已比较记录文件: %s", compared_path)
    else:
        compared_path = None
        logger.info("  已比较记录: 未配置（禁用跳过）")
    logger.info("-" * 60)
    # endregion

    # region 步骤3: 执行机构变更比较任务
    logger.info("步骤3: 执行机构变更比较任务")
    written, err = task(
        change_config=change_config,
        database_config=database_config,
        logger=logger,
    )
    logger.info("  变更比较完成，写入=%d，失败=%d", written, err)
    logger.info("-" * 60)
    # endregion

    # region 步骤4: 结果汇总
    logger.info("步骤4: 结果汇总")
    total = written + err
    logger.info("  写入: %d，失败: %d，合计: %d", written, err, total)

    return {"ok": True, "total": total, "written": written, "inserted": written, "skipped": 0, "error": err}
    # endregion


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """CFDI 机构变更比较 run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
