"""CFDI 勘误 run 模块"""

import logging
from configparser import ConfigParser
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, Optional

from common.database import SQLiteClient
from common.log import remove_console_handlers, restore_handlers_form_section
from common.worker import worker_run
from database.cfdi_institutions import get_cfdi_institutions_not_updated_not_deleted_count
from utils.config import load_database_config, load_erratum_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """勘误主流程：加载 [erratum].process_dir、temp_dir，处理目录并重命名不一致文件，结果汇总。"""

    # region 步骤1: 加载配置

    logger.info("步骤1: 初始化配置")

    try:
        erratum_config = load_erratum_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # region 步骤2: 检查是否可执行勘误（is_update=1 且 is_deleted=0 的数量须为 0）

    logger.info("步骤2: 检查是否可执行勘误（is_update=1 且 is_deleted=0 的数量须为 0）")
    try:
        db_cfg = load_database_config(config, logger)
        with closing(SQLiteClient(db_cfg.database_path, db_cfg)) as db:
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

    logger.info("-" * 60)

    # endregion

    # region 步骤3: 处理目录

    logger.info("步骤3: 处理目录")

    # 统计目录下的 HTML 文件总数
    html_files = list(Path(erratum_config.download_dir).glob("*.html"))
    html_files = [f for f in html_files if f.is_file()]
    total_files = len(html_files)

    logger.info("  文件总数: %d", total_files)
    if total_files == 0:
        logger.info("  目录下无 HTML 文件，跳过勘误")
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 1, "error": 0}

    logger.info("-" * 60)

    # endregion

    # region 步骤4: 执行勘误任务

    logger.info("步骤4: 执行勘误任务")

    remove_console_handlers(logger)
    renamed = 0
    err = 0

    try:
        renamed, err = task(erratum_config, total_files, html_files, logger)
        logger.info("  勘误完成，重命名=%d，失败=%d", renamed, err)
    except Exception as e:
        logger.error("  勘误任务失败: %s", e, exc_info=True)
    finally:
        restore_handlers_form_section(logger, config, section)

    logger.info("-" * 60)

    # endregion

    # region 步骤5: 结果汇总

    logger.info("步骤5: 结果汇总")

    total = renamed + err
    logger.info("  重命名: %d，失败: %d，合计: %d", renamed, err, total)

    return {"ok": True, "total": total, "inserted": renamed, "skipped": 0, "error": err}

    # endregion


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """CFDI 勘误 run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
