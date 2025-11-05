"""CDE 数据抓取主入口

读取配置文件，初始化配置信息，并调用抓取程序执行数据抓取任务。
"""

import os
import sys
from pathlib import Path
from typing import Dict

# 必须在导入项目模块之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.log import setup_logger_from_config

from spiders.cde.config import load_and_validate_config
from spiders.cde.parser.run import run as parser_run
from spiders.cde.scraper.run import run as scraper_run
from spiders.cde.store.run import run as store_run

# isort: on


def _run(full_config: Dict):
    """执行抓取、解析和存储任务

    Args:
        full_config: 完整配置字典
    """
    # 1. 调用抓取程序，传入配置信息（enabled 判断在 scraper/run.py 中）
    scraper_run(full_config)

    # 2. 调用解析程序，传入配置信息（enabled 判断在 parser/run.py 中）
    parser_run(full_config)

    # 3. 调用存储程序，传入配置信息（enabled 判断在 store/run.py 中）
    store_run(full_config)


def main():
    """主函数

    读取配置文件，初始化日志，验证配置信息，并将配置传递给各个任务模块执行。

    配置字典包含以下字段（按顺序）：
        - log: 日志配置字典
        - scraper: 抓取器配置字典（包含浏览器配置）
        - parser: 解析配置字典
        - store: 存储配置字典（包含 SQLite 配置）
    """
    # 获取配置文件路径（配置文件在当前目录下）
    config_path = Path(__file__).parent / "config.ini"

    # 加载并验证配置
    print(f"加载配置文件: {config_path}")
    success, full_config, error_msg = load_and_validate_config(config_path)
    if not success:
        print(f"[错误] {error_msg}")
        return

    # 初始化日志（统一在入口处初始化所有模块的 logger）
    log_config = full_config.get("log", {})
    log_dir = log_config.get("log_dir")

    # 初始化主入口 logger
    setup_logger_from_config(
        config=full_config,
        logger_name=__name__,
        default_log_filename="run.log",
        default_log_dir=log_dir,
    )

    # 初始化抓取模块 logger
    setup_logger_from_config(
        config=full_config,
        logger_name="spiders.cde.scraper.run",
        default_log_filename="scraper.log",
        default_log_dir=log_dir,
    )

    # 初始化抓取任务模块 logger
    setup_logger_from_config(
        config=full_config,
        logger_name="spiders.cde.scraper.task",
        default_log_filename="scraper.log",
        default_log_dir=log_dir,
    )

    # 初始化解析模块 logger
    setup_logger_from_config(
        config=full_config,
        logger_name="spiders.cde.parser.run",
        default_log_filename="parser.log",
        default_log_dir=log_dir,
    )

    # 初始化解析任务模块 logger
    setup_logger_from_config(
        config=full_config,
        logger_name="spiders.cde.parser.task",
        default_log_filename="parser.log",
        default_log_dir=log_dir,
    )

    # 初始化存储模块 logger
    setup_logger_from_config(
        config=full_config,
        logger_name="spiders.cde.store.run",
        default_log_filename="store.log",
        default_log_dir=log_dir,
    )

    # 执行任务
    _run(full_config)


if __name__ == "__main__":
    main()
