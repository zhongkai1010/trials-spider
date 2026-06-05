"""应用管道运行器。

提供 ``run_standard_pipeline()`` 统一入口，消除各 ``apps/*/main.py`` 中的重复代码。
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from configparser import ConfigParser

from common.config import (
    get_app_name,
    get_worker_display_name,
    is_worker_enabled,
    load_config,
    load_database_config,
)
from common.constants import (
    CONFIG_FILE,
    RESULT_ERROR,
    RESULT_INSERTED,
    RESULT_OK,
    RESULT_SKIPPED,
    RESULT_TOTAL,
)
from common.log import close_file_sink, load_log_config, setup_app_logger, setup_worker_logger
from database import create_tables, init_db

__all__ = ["run_standard_pipeline"]


def _init_database(config: ConfigParser, logger) -> None:
    """初始化数据库表结构。"""
    logger.info("  开始初始化数据库表结构")
    # 加载数据库配置
    db_cfg = load_database_config(config, logger)
    # 初始化数据库连接
    init_db(db_cfg)
    # 创建数据库表
    create_tables()
    logger.info("  数据库表结构初始化完成")


def _run_workers(config: ConfigParser, logger, worker_classes: list[type]) -> None:
    """遍历 worker 列表并依次执行。"""
    for worker_cls in worker_classes:
        section = worker_cls.SECTION
        name = get_worker_display_name(config, section)
        if not is_worker_enabled(config, section):
            logger.info("<blue>{}</blue>", "=" * 60)
            logger.warning("<blue>[{}] 已禁用，跳过</blue>", name)
            logger.info("<blue>{}</blue>", "=" * 60)
            continue
        logger.info("<blue>{}</blue>", "=" * 60)
        logger.info("<blue>[{}] Worker 开始执行 </blue>", name)
        logger.info("<blue>{}</blue>", "=" * 60)
        log_cfg = load_log_config(config, section)
        worker_logger = setup_worker_logger(config, section)
        worker = worker_cls(config, worker_logger)
        result = worker.empty_result()
        try:
            result = worker.execute()
            worker.log_execute_summary(result)
        finally:
            close_file_sink(log_cfg.log_target)
        ok = result.get(RESULT_OK, False)
        inserted = result.get(RESULT_INSERTED, 0)
        skipped = result.get(RESULT_SKIPPED, 0)
        total = result.get(RESULT_TOTAL, 0)
        error = result.get(RESULT_ERROR, 0)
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
                total,
                inserted,
                skipped,
                error,
            )
        logger.info("")


def run_standard_pipeline(
    worker_classes: list[type],
    caller_file: str | None = None,
) -> None:
    """标准应用管道：配置 → 日志 → 数据库 → Worker 遍历。

    Args:
        worker_classes: Worker 类列表，按顺序执行。每个类需有 ``SECTION`` 类变量
                       且继承自 ``BaseWorker``。
        caller_file: 调用方 ``__file__``，用于定位同目录下的 ``config.ini``。
                     为 ``None`` 时使用当前工作目录。
    """
    config_path = Path(caller_file).parent / CONFIG_FILE if caller_file else Path(CONFIG_FILE)
    config = load_config(config_path)

    app_name = get_app_name(config)

    logger = setup_app_logger(config)

    logger.info("<green>{}</green>", "=" * 60)
    logger.info("<green>{} 任务开始执行</green>", app_name)
    logger.info("<green>{}</green>", "=" * 60)

    # 初始化数据库
    _init_database(config, logger)

    # 执行 worker
    _run_workers(config, logger, worker_classes)

    logger.info("<green>{}</green>", "=" * 60)
    logger.info("<green>{} 任务结束执行</green>", app_name)
    logger.info("<green>{}</green>", "=" * 60)
