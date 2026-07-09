"""MySQL 数据同步至 SQLite。

执行流程：依次执行各 sync worker。
"""

from __future__ import annotations

import sys
from importlib import import_module
from pathlib import Path
from typing import Any

from apps.syn_sqlite.utils.table_sync import parse_csv_names
from common.config import load_config
from common.constants import CONFIG_MAIN_NAME, CONFIG_MAIN_SECTION
from common.log import setup_app_logger

APP_NAME = "MySQL 数据同步至 SQLite"


def _get_worker_classes() -> list[tuple[Any, str]]:
    """加载本应用注册的 Worker 类。"""
    workers_module = import_module("workers")
    get_worker_classes = getattr(workers_module, "get_worker_classes")
    return get_worker_classes()


def main() -> None:
    """程序入口，依次执行各 sync worker。"""
    config_path = Path(__file__).parent / "config.ini"
    config = load_config(config_path)

    app_name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback=APP_NAME)
    logger = setup_app_logger(config)

    logger.info("=" * 60)
    logger.info("{} 任务开始执行", app_name)
    logger.info("=" * 60)

    workers = _get_worker_classes()
    run_workers = parse_csv_names(config.get(CONFIG_MAIN_SECTION, "run_workers", fallback=""))  # 读取 Worker 白名单配置
    known_workers = {section for _, section in workers}
    missing_workers = [section for section in run_workers if section not in known_workers]
    if missing_workers:  # Worker 名称拼错时仅提示，避免影响其它正确配置
        logger.warning("run_workers 包含未知 Worker，将忽略: {}", ", ".join(missing_workers))

    for worker_cls, section in workers:  # 按配置顺序依次执行各 SQLite 同步 Worker
        if run_workers and section not in run_workers:  # 配置白名单时跳过未选中的 Worker
            logger.info("[{}] 未在 run_workers 中，跳过", section)
            continue
        enabled = config.getboolean(section, "enabled", fallback=True)
        name = config.get(section, "name", fallback=section).strip() or section
        logger.info("-" * 60)
        logger.info("[{}] 开始", name)
        logger.info("-" * 60)
        if enabled:  # 当前 Worker 启用时才执行同步
            worker = worker_cls(config, logger)
            worker.run(config_path)
        else:
            logger.info("[{}] 任务已禁用", name)
        logger.info("")

    logger.info("=" * 60)
    logger.info("{} 任务结束执行", app_name)
    logger.info("=" * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n程序被用户中断\n")
        sys.exit(1)
