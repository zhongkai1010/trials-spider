"""CFDI 机构变更比较 run 模块

提供 run 入口及执行逻辑：
1. 加载配置（比较目录、数据库）
2. 读取已比较记录配置（compared_file）
3. 数据库初始化
4. 按日期子目录两两比较 HTML，有差异则 upsert 到 cfdi_institution_changes
5. 结果汇总
"""

import logging
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict

from constants import APP_NAME
from utils.config import initialize_database_if_needed, load_database_config

from .task import task


def _run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """机构变更比较主流程

    执行流程：
    1. 加载配置（[change].compare_dir；数据库通用）
    2. 读取已比较记录配置（[change].compared_file）
    3. 数据库初始化（若 init_database=True）
    4. 按日期子目录两两比较，有差异则 upsert cfdi_institution_changes
    5. 结果汇总
    """
    logger.info("步骤1: 加载配置和初始化")

    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    db_cfg = load_database_config(config, config_path)
    database_path = db_cfg.get("database_path")
    use_wal_mode = db_cfg.get("use_wal_mode", True)

    raw = config.get("change", "compare_dir", fallback="").strip()
    if not raw:
        logger.error("  [change] 比较目录 compare_dir 未配置")
        return {"ok": False, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}

    compare_dir = Path(raw)
    if not compare_dir.is_absolute():
        compare_dir = (config_path.parent / raw).resolve()
    else:
        compare_dir = compare_dir.resolve()

    if not database_path or not str(database_path).strip():
        logger.error("  数据库路径不能为空")
        return {"ok": False, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("  比较目录: %s", compare_dir)
    logger.info("  数据库: %s，WAL=%s", database_path, use_wal_mode)
    logger.info("-" * 60)

    logger.info("步骤2: 读取已比较记录配置")
    compared_file = config.get("change", "compared_file", fallback="compared.json").strip()
    if compared_file:
        compared_path = compare_dir / compared_file
        logger.info("  已比较记录文件: %s", compared_path)
    else:
        compared_path = None
        logger.info("  已比较记录: 未配置（禁用跳过）")
    logger.info("-" * 60)

    logger.info("步骤3: 数据库初始化")
    database_path_resolved = initialize_database_if_needed(
        logger=logger,
        config=config,
        init_database=init_database,
        config_path=config_path,
    )
    if database_path_resolved is None:
        return {"ok": False, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    logger.info("步骤4: 执行机构变更比较任务")
    written, err = task(
        compare_dir=compare_dir,
        compared_path=compared_path,
        database_path=str(database_path_resolved),
        use_wal_mode=use_wal_mode,
        logger=logger,
        busy_timeout_ms=db_cfg.get("busy_timeout_ms", 30000),
    )
    logger.info("  变更比较完成，写入=%d，失败=%d", written, err)
    logger.info("-" * 60)

    logger.info("步骤5: 结果汇总")
    total = written + err
    logger.info("  写入: %d，失败: %d，合计: %d", written, err, total)

    return {"ok": True, "total": total, "written": written, "inserted": written, "skipped": 0, "error": err}


def run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """机构变更比较 run 入口

    协调整个变更比较流程，记录开始/结束日志并返回统计。
    """
    task_name = config.get("change", "name", fallback="机构变更比较")
    app_name = f"{APP_NAME}-{task_name}"

    logger.info("[%s] 开始执行", app_name)
    logger.info("-" * 60)

    result = _run(logger, config, init_database)

    logger.info("-" * 60)
    logger.info("[%s] 结束执行", app_name)
    return result
