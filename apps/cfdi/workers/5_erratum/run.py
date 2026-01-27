"""CFDI 勘误 run 模块

提供 run 入口及执行逻辑：
1. 加载配置（处理目录）
2. 读取已执行目录记录配置（processed_dirs_file）
3. 遍历所有子目录的 HTML，解析备案号，若文件名与备案号不一致则重命名
4. 结果汇总
"""

import logging
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict

from constants import APP_NAME

from .task import task


def _run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """勘误主流程

    执行流程：
    1. 加载 [erratum].process_dir、temp_dir
    2. 读取已执行目录记录配置（[erratum].processed_dirs_file）
    3. 遍历所有子目录的 HTML，解析备案号，不一致则重命名为 {备案号}.html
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

    logger.info("步骤2: 读取已执行目录记录配置")
    processed_dirs_file = config.get("erratum", "processed_dirs_file", fallback="processed_dirs.json").strip()
    if processed_dirs_file:
        processed_dirs_path = process_dir / processed_dirs_file
        logger.info("  已执行目录记录文件: %s", processed_dirs_path)
    else:
        processed_dirs_path = None
        logger.info("  已执行目录记录: 未配置（禁用跳过）")
    logger.info("-" * 60)

    logger.info("步骤3: 执行勘误任务")
    renamed, err = task(
        process_dir=process_dir,
        processed_dirs_path=processed_dirs_path,
        logger=logger,
        temp_dir=temp_dir,
    )
    logger.info("  勘误完成，重命名=%d，失败=%d", renamed, err)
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
