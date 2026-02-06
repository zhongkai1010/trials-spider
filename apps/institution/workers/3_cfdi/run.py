"""CIDF数据机构名称清理与映射 run 模块。

职责：
1. 加载配置和初始化
2. 获取 cfdi_institutions 中需要处理的记录总数
3. 开启多线程池处理记录
4. 汇总结果
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from typing import Dict, Optional

from apps.institution.utils.config import load_cidf_config
from apps.institution.utils.database import fetch_cfdi_institution_names
from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.worker import worker_run

from .task import task


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """CIDF数据机构名称清理与映射主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        cidf_config = load_cidf_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    log_config = load_log_config(config, section, log_filename=cidf_config.log_filename)
    logger.info("  数据库路径: %s", cidf_config.database_path)
    logger.info("  CFDI数据库路径: %s", cidf_config.cfdi_db_path)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 获取需要处理的记录总数

    logger.info("步骤2: 获取 cfdi_institutions 中需要处理的记录总数")
    db = SQLiteClient(cidf_config.cfdi_db_path)
    try:
        records = fetch_cfdi_institution_names(db)
        total = len(records)
    except Exception as e:
        logger.error("  查询失败: %s", e)
        try:
            db.close()
        except Exception:
            pass
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    finally:
        try:
            db.close()
        except Exception:
            pass

    logger.info("  需要处理的记录总数: %d", total)
    logger.info("-" * 60)

    if total <= 0:
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # endregion

    # region 步骤3: 开启多线程池处理记录

    logger.info("步骤3: 开启多线程池处理记录")
    thread_count = max(1, cidf_config.thread_count)
    logger.info("  线程数: %d", thread_count)
    remove_console_handlers(logger)

    inserted = 0
    skipped = 0
    error = 0

    try:
        db_client = SQLiteClient(
            cidf_config.database_path,
            cidf_config,
        )
        try:
            for record in records:
                stats = task(record, db_client, logger)
                inserted += stats.get("inserted", 0)
                skipped += stats.get("skipped", 0)
                error += stats.get("error", 0)
        finally:
            db_client.close()
    finally:
        restore_handlers_from_config(logger, log_config)

    logger.info("-" * 60)

    # endregion

    # region 步骤4: 汇总结果

    logger.info("步骤4: 汇总结果")
    logger.info("  总处理条数: %d", total)
    logger.info("  新增: %d", inserted)
    logger.info("  跳过(已存在): %d", skipped)
    logger.info("  错误数: %d", error)
    if total > 0:
        logger.info("  成功率: %.2f%%", ((inserted + skipped) / total * 100))
    logger.info("-" * 60)

    # endregion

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
) -> Dict[str, int | bool]:
    """CIDF数据机构名称清理与映射 run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
