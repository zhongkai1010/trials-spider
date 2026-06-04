"""应用管道运行器。

提供 ``run_standard_pipeline()`` 统一入口，消除各 ``apps/*/main.py`` 中的重复代码。
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from configparser import ConfigParser

from common.config import load_config, load_database_config
from common.constants import CONFIG_MAIN_NAME, CONFIG_MAIN_SECTION
from common.log import setup_app_logger, setup_worker_logger
from database import create_tables, init_db

__all__ = ["run_standard_pipeline"]


def _init_database(config: ConfigParser, logger, *, silent: bool = False) -> None:
    """初始化数据库表结构。"""
    db_cfg = load_database_config(config, logger)
    if not silent:
        logger.info("  初始化数据库表结构")
    init_db(db_cfg)
    create_tables()
    if not silent:
        logger.info("  数据库表结构初始化完成")


def _run_workers(config: ConfigParser, logger, worker_classes: list[type]) -> None:
    """遍历 worker 列表并依次执行。"""
    for worker_cls in worker_classes:
        section = worker_cls.SECTION
        name = config.get(section, "name", fallback=section)
        enabled = config.getboolean(section, "enabled", fallback=True)
        if not enabled:
            logger.warning("  [{}] 已禁用，跳过", section)
            continue
        logger.info("-" * 60)
        logger.info("  开始执行: {}", name)
        worker_logger = setup_worker_logger(config, section)
        worker = worker_cls(config, worker_logger)
        result = worker.execute()
        ok = result.get("ok", False)
        inserted = result.get("inserted", 0)
        skipped = result.get("skipped", 0)
        total = result.get("total", 0)
        error = result.get("error", 0)
        logger.info(
            "  {}: {} — 新增 {}, 跳过 {}, 失败 {}",
            name,
            "成功" if ok else "部分失败",
            inserted,
            skipped,
            error,
        )
        if total > 0 and total != inserted + skipped + error:
            logger.info(
                "    明细: 总 {}, 新增 {}, 跳过 {}, 错误 {}",
                total, inserted, skipped, error,
            )
        logger.info("")


def run_standard_pipeline(
    worker_classes: list[type],
    caller_file: str | None = None,
    *,
    init_db_before_logger: bool = False,
) -> None:
    """标准应用管道：配置 → 日志 → 数据库 → Worker 遍历。

    Args:
        worker_classes: Worker 类列表，按顺序执行。每个类需有 ``SECTION`` 类变量
                       且继承自 ``BaseWorker``。
        caller_file: 调用方 ``__file__``，用于定位同目录下的 ``config.ini``。
                     为 ``None`` 时使用当前工作目录。
        init_db_before_logger: 是否在初始化 logger 之前先初始化数据库。
                               仅 ``cde`` 应用需要（历史遗留，计划修复）。
    """
    config_path = Path(caller_file).parent / "config.ini" if caller_file else Path("config.ini")
    config = load_config(config_path)

    app_name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback="app")

    if init_db_before_logger:
        _init_database(config, None, silent=True)

    logger = setup_app_logger(config)

    logger.info("=" * 60)
    logger.info("{} 任务开始执行", app_name)
    logger.info("=" * 60)

    if not init_db_before_logger:
        _init_database(config, logger)

    _run_workers(config, logger, worker_classes)

    logger.info("=" * 60)
    logger.info("{} 任务结束执行", app_name)
    logger.info("=" * 60)
