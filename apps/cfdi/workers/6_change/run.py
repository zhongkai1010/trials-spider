"""CFDI 机构变更比较 run 模块

提供 run 入口及执行逻辑（由 common.worker.worker_run 统一调度）：
1. 加载配置（数据库、[cfdi] 下载目录）
2. 检查 cfdi_institutions 中 is_update=1 且 is_deleted=0 的数量须为 0 才执行，否则跳过
3. 读取下载目录下所有 HTML，解析后与数据库按 registration_number 比对，有差异则写入 cfdi_institution_changes
4. 结果汇总
"""

import logging
from configparser import ConfigParser
from contextlib import closing
from typing import Any, Dict, Optional

from common.database import SQLiteClient
from common.worker import worker_run
from database.cfdi_institutions import get_cfdi_institutions_not_updated_not_deleted_count
from utils.config import load_change_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """机构变更比较主流程。仅当 is_update=1 且 is_deleted=0 的数量为 0 时执行。"""
    # region 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    try:
        change_config = load_change_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)
    # endregion

    # region 步骤2: 检查是否可执行（is_update=1 且 is_deleted=0 的数量须为 0）
    logger.info("步骤2: 检查是否可执行（is_update=1 且 is_deleted=0 的数量须为 0）")
    try:
        with closing(SQLiteClient(change_config.database_path, change_config)) as db:
            updated_count = get_cfdi_institutions_not_updated_not_deleted_count(db)
        if updated_count > 0:
            logger.info(
                "  cfdi_institutions 中 is_update=1 且 is_deleted=0 的数量为 %d，大于 0，跳过本 worker",
                updated_count,
            )
            return {"ok": True, "total": 0, "inserted": 0, "skipped": 1, "error": 0}
    except Exception as e:
        logger.error("  查询数据库失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("  条件满足，继续执行")
    logger.info("-" * 60)
    # endregion

    # region 步骤3: 执行机构变更比较任务
    logger.info("步骤3: 执行机构变更比较任务")
    written, err = task(change_config, logger)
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
