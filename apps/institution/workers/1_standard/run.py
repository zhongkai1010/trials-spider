"""标准机构名称基础数据 run 模块。

职责：
1. 加载配置和初始化
2. 读取 trials_standard_institutions 的全量数据（用于合并）
3. 读取配置的 standard_file_path 标准机构 JSON，按 name 分组合并 raw_clean_name→aliases，并与步骤2数据合并
4. 读取 cfdi_institutions 表并合并到 merged_items（不直接写库）
5. 统一遍历 merged_items，调用 upsert_standard_institution 写入；对已有记录追加更新 aliases（去重）
6. 根据 trials_standard_institutions 重新生成 standard_file 并覆盖写入
"""

from __future__ import annotations

import logging
from configparser import ConfigParser
from typing import Dict, Optional

from common.worker import worker_run
from utils.config import load_standard_config

from .task import task_read_cfdi, task_read_db, task_read_standard_file, task_write_db, task_write_standard_file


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

    # region 步骤2: 查询 trials_standard_institutions 全量数据（用于合并）

    try:
        standard_rows = task_read_db(
            standard_config=standard_config,
            logger=logger,
        )
    except Exception as e:
        logger.error("  查询失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "updated": 0, "skipped": 0, "error": 1}

    # endregion

    # region 步骤3: 读取 standard_file 标准机构 JSON，按 name 分组合并 aliases，并与 DB 合并

    standard_rows, error_step3 = task_read_standard_file(
        standard_config=standard_config,
        standard_rows=standard_rows,
        logger=logger,
    )
    if error_step3:
        return {"ok": False, "total": 0, "inserted": 0, "updated": 0, "skipped": 0, "error": 1}

    # endregion

    # region 步骤4: 从 cfdi_institutions 读取数据并合并到 merged_items（不直接写库）
    standard_rows, error_cfdi = task_read_cfdi(
        standard_config=standard_config,
        standard_rows=standard_rows,
        logger=logger,
    )

    # endregion

    # region 步骤5: 遍历合并后的数据，调用 upsert_standard_institution 写入，并合并更新 aliases

    inserted, updated, skipped, error, total_processed = task_write_db(
        standard_config=standard_config,
        standard_rows=standard_rows,
        logger=logger,
    )

    # endregion

    # region 步骤6: 根据 state_by_name 重新生成 standard_file 并覆盖

    standard_file = str(getattr(standard_config, "standard_file", "") or "").strip()
    error_standard_file = task_write_standard_file(
        standard_rows=standard_rows,
        standard_file=standard_file,
        logger=logger,
    )

    total_error = error + error_cfdi + error_standard_file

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
