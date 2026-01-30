"""CFDI 勘误 run 模块

提供 run 入口及执行逻辑（由 common.worker.worker_run 统一调度）：
1. 加载配置
2. 处理目录（统计文件总数）
3. 遍历目录下的 HTML，解析备案号，若文件名与备案号不一致则重命名
4. 结果汇总
"""

import logging
from configparser import ConfigParser
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, Optional

from common.log import get_log_config_from_config, remove_console_handlers, restore_handlers_from_config
from common.worker import worker_run
from utils.config import load_erratum_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """勘误主流程：加载 [erratum].process_dir、temp_dir，处理目录并重命名不一致文件，结果汇总。"""
    # region 步骤1: 加载配置
    logger.info("步骤1: 加载配置")

    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    erratum_config = load_erratum_config(config, config_path, logger)

    process_dir = erratum_config.process_dir
    temp_dir = erratum_config.temp_dir

    logger.info("-" * 60)

    logger.info("步骤2: 处理目录")
    if not process_dir.is_dir():
        logger.error("  处理目录不存在或不是目录: %s", process_dir)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 统计目录下的 HTML 文件总数
    html_files = list(process_dir.glob("*.html"))
    html_files = [f for f in html_files if f.is_file()]
    total_files = len(html_files)

    logger.info("  文件总数: %d", total_files)
    logger.info("-" * 60)
    # endregion

    # region 步骤3: 执行勘误任务
    logger.info("步骤3: 执行勘误任务")
    remove_console_handlers(logger)

    renamed = 0
    err = 0

    try:
        renamed, err = task(
            process_dir=process_dir,
            logger=logger,
            temp_dir=temp_dir,
        )
        logger.info("  勘误完成，重命名=%d，失败=%d", renamed, err)
    except Exception as e:
        logger.error("  勘误任务失败: %s", e, exc_info=True)
    finally:
        worker_log_filename = erratum_config.log_filename.strip() or None
        log_config = get_log_config_from_config(config, section=section)
        if worker_log_filename is not None:
            log_config = replace(log_config, log_filename=worker_log_filename)
        log_config = replace(log_config, clear_all=False)
        restore_handlers_from_config(logger, log_config)
    logger.info("-" * 60)
    # endregion

    # region 步骤4: 结果汇总
    logger.info("步骤4: 结果汇总")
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
