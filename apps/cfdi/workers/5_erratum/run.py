"""CFDI 勘误 run 模块

提供 run 入口及执行逻辑：
1. 加载配置
2. 处理目录（统计文件总数）
3. 遍历目录下的 HTML，解析备案号，若文件名与备案号不一致则重命名
4. 结果汇总
"""

import logging
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict

from common.log import remove_console_handlers, restore_handlers_from_config
from constants import APP_NAME

from .task import task


def _run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """勘误主流程

    执行流程：
    1. 加载 [erratum].process_dir、temp_dir
    2. 处理目录（统计文件总数）
    3. 遍历目录下的 HTML，解析备案号，不一致则重命名为 {备案号}.html
    4. 结果汇总
    """
    logger.info("步骤1: 加载配置")

    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"

    raw = config.get("erratum", "process_dir", fallback="").strip()
    if not raw:
        logger.error("  [erratum] 处理目录 process_dir 未配置")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    process_dir = Path(raw)
    if not process_dir.is_absolute():
        process_dir = (config_path.parent / raw).resolve()
    else:
        process_dir = process_dir.resolve()

    logger.info("  处理目录: %s", process_dir)

    temp_raw = config.get("erratum", "temp_dir", fallback="").strip()
    if not temp_raw:
        temp_dir = process_dir / ".erratum_tmp"
    else:
        temp_dir = Path(temp_raw)
        if not temp_dir.is_absolute():
            temp_dir = (process_dir / temp_raw).resolve()
        else:
            temp_dir = temp_dir.resolve()
    logger.info("  临时目录: %s", temp_dir)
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
        # 恢复控制台 / 文件 handler 时，继续使用 erratum 节点里的 log_filename
        worker_log_filename = config.get("erratum", "log_filename", fallback=None)
        if worker_log_filename is not None:
            worker_log_filename = worker_log_filename.strip() or None
        restore_handlers_from_config(
            logger,
            config,
            clear_all=False,
            log_filename_override=worker_log_filename,
        )
    logger.info("-" * 60)

    logger.info("步骤4: 结果汇总")
    total = renamed + err
    logger.info("  重命名: %d，失败: %d，合计: %d", renamed, err, total)

    return {"ok": True, "total": total, "inserted": renamed, "skipped": 0, "error": err}


def run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """勘误 run 入口

    协调整个勘误流程，记录开始/结束日志并返回统计。
    """
    task_name = config.get("erratum", "name", fallback="勘误")
    app_name = f"{APP_NAME}-{task_name}"

    logger.info("[%s] 开始执行", app_name)
    logger.info("-" * 60)

    result = _run(logger, config, init_database)

    logger.info("-" * 60)
    logger.info("[%s] 结束执行", app_name)
    return result
