"""标准机构名称基础数据 run 模块。

职责：
1. 加载配置和初始化
2. 从 cfdi_institutions 读取数据，解析为 standard_rows（扩展条目）
3. 从配置 standard_file 读取 xlsx，解析为 standard_rows（扩展条目）
4. 合并 CFDI 与 xlsx 的 standard_rows（以 xlsx 为准）
5. 新的 standard_rows 写入 trials_standard_institutions
6. 从 trials_standard_institutions 导出最新 xlsx 覆盖 standard_file
"""

from __future__ import annotations

import logging
from configparser import ConfigParser
from pathlib import Path
from typing import Dict, Optional

from common.database import SQLiteClient
from common.worker import worker_run
from utils.config import load_standard_config
from utils.standard_export_xlsx import export_standard_institutions_by_province_xlsx
from utils.standard_import_xlsx import parse_standard_rows_from_xlsx

from .task import (
    task_merge_standard_rows_by_xlsx_priority,
    task_read_cfdi,
    task_write_db,
)


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """标准机构名称基础数据主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        standard_config = load_standard_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # endregion

    # region 步骤2: 从 cfdi_institutions 读取数据并解析为 standard_rows

    logger.info("步骤2: 从 cfdi_institutions 读取并解析 standard_rows")
    try:
        cfdi_rows, error_cfdi = task_read_cfdi(
            standard_config=standard_config,
            logger=logger,
        )
    except Exception as e:
        logger.error("  CFDI 读取失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "updated": 0, "skipped": 0, "error": 1}

    logger.info("  CFDI 扩展条目数: %d", len(cfdi_rows))
    if error_cfdi:
        logger.warning("  CFDI 解析存在错误（error_cfdi=%d），将尽量继续后续步骤。", error_cfdi)
    logger.info("-" * 60)
    # endregion

    # region 步骤3: 通过配置 standard_file 读取 xlsx 并解析为 standard_rows
    logger.info("步骤3: 从标准配置读取 xlsx 并解析 standard_rows")
    standard_file = str(getattr(standard_config, "standard_file", "") or "").strip()
    if not standard_file.lower().endswith(".xlsx"):
        logger.error("  standard_file 必须是 xlsx: %s", standard_file)
        return {"ok": False, "total": 0, "inserted": 0, "updated": 0, "skipped": 0, "error": 1}

    xlsx_rows, error_step3 = parse_standard_rows_from_xlsx(
        Path(standard_file),
        logger=logger,
    )
    if error_step3:
        return {"ok": False, "total": 0, "inserted": 0, "updated": 0, "skipped": 0, "error": 1}

    logger.info("  xlsx 扩展条目数: %d", len(xlsx_rows))
    logger.info("  xlsx 来源: %s", standard_file)
    logger.info("-" * 60)
    # endregion

    # region 步骤4: 合并 CFDI 与 xlsx 的 standard_rows（以 xlsx 为准）
    logger.info("步骤4: 合并 CFDI 与 xlsx 的 standard_rows（以 xlsx 为准）")
    standard_rows, error_step4 = task_merge_standard_rows_by_xlsx_priority(
        cfdi_rows=cfdi_rows,
        xlsx_rows=xlsx_rows,
        logger=logger,
    )
    logger.info("  合并结果扩展条目数: %d（去重后）", len(standard_rows))
    if error_step4:
        logger.warning("  步骤4 合并失败（error_step4=%d），后续将按结果继续。", error_step4)
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 遍历合并后的数据，调用 upsert_standard_institution 写入，并合并更新 aliases

    logger.info("步骤5: 写入 trials_standard_institutions（upsert + aliases 合并）")
    inserted, updated, skipped, error, total_processed = task_write_db(
        standard_config=standard_config,
        standard_rows=standard_rows,
        logger=logger,
    )
    logger.info(
        "  写入统计: total=%d, inserted=%d, updated=%d, skipped=%d, error=%d",
        total_processed,
        inserted,
        updated,
        skipped,
        error,
    )
    logger.info("-" * 60)

    # endregion

    # region 步骤6: 从 DB 导出最新 standard xlsx

    logger.info("步骤6: 从 DB 导出最新 standard xlsx（覆盖 standard_file）")
    standard_file = str(getattr(standard_config, "standard_file", "") or "").strip()
    error_export = 0
    dbw = SQLiteClient(standard_config.database_path, standard_config)
    try:
        export_standard_institutions_by_province_xlsx(
            dbw,
            output_path=Path(standard_file),
        )
    except Exception as e:
        error_export = 1
        logger.error("  导出标准机构 xlsx 失败: %s", e, exc_info=True)
    finally:
        try:
            dbw.close()
        except Exception:
            pass

    if error_export == 0:
        logger.info("  导出成功: %s", standard_file)
    else:
        logger.warning("  导出失败（error_export=%d），请检查日志。", error_export)

    logger.info("-" * 60)

    total_error = error + error_cfdi + error_step4 + error_export

    # endregion

    return {
        "ok": total_error == 0,
        "total": total_processed,
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "error": total_error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """标准机构名称基础数据 run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
