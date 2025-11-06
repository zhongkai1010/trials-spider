"""CHICTR 数据抓取主入口

读取配置文件，初始化配置信息，并调用抓取程序执行数据抓取任务。
"""

import os
import signal
import sys
from pathlib import Path
from typing import Dict

# 必须在导入项目模块之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.ini import load_ini
from common.log import setup_logger_from_config

from spiders.ctr.config import (
    build_full_config,
    validate_download_config,
    validate_parser_config,
    validate_scraper_config,
)
from spiders.ctr.download.run import run as download_run
from spiders.ctr.parser.run import run as parser_run
from spiders.ctr.scraper.run import run as scraper_run

# 全局停止标志
_stop_requested = False


def _signal_handler(signum, frame):
    """信号处理函数，用于优雅停止程序"""
    global _stop_requested
    if not _stop_requested:
        _stop_requested = True
    else:
        sys.exit(1)


def _run(full_config: Dict):
    """执行抓取和下载任务

    Args:
        full_config: 完整配置字典
    """
    global _stop_requested

    # 验证抓取器配置
    scraper_config = full_config.get("scraper", {})
    valid, error_msg = validate_scraper_config(scraper_config)
    if not valid:
        logger = logging.getLogger(__name__)
        logger.error(f"配置验证失败: {error_msg}")
        return

    # 验证下载器配置
    download_config = full_config.get("download", {})
    valid, error_msg = validate_download_config(download_config)
    if not valid:
        logger = logging.getLogger(__name__)
        logger.error(f"下载配置验证失败: {error_msg}")
        return

    # 验证解析器配置
    parser_config = full_config.get("parser", {})
    valid, error_msg = validate_parser_config(parser_config)
    if not valid:
        logger = logging.getLogger(__name__)
        logger.error(f"解析配置验证失败: {error_msg}")
        return

    # 执行抓取任务
    if not _stop_requested:
        try:
            scraper_run(full_config)
        except KeyboardInterrupt:
            _stop_requested = True

    # 执行下载任务
    if not _stop_requested:
        try:
            download_run(full_config)
        except KeyboardInterrupt:
            _stop_requested = True

    # 执行解析任务
    if not _stop_requested:
        try:
            parser_run(full_config)
        except KeyboardInterrupt:
            _stop_requested = True


def main():
    """主函数

    读取配置文件，初始化日志，验证配置信息，并将配置传递给抓取程序执行数据抓取任务。
    支持通过 Ctrl+C 优雅停止程序。
    """
    global _stop_requested

    # 注册信号处理器，支持 Ctrl+C 优雅停止
    # 注意：signal.SIGINT 在 Windows 上可用，但行为可能略有不同
    try:
        signal.signal(signal.SIGINT, _signal_handler)
    except (ValueError, OSError):
        # 如果信号注册失败（某些特殊环境），只依赖 KeyboardInterrupt 处理
        pass

    try:
        # 获取配置文件路径（读取当前文件所在目录下的 config.ini）
        config_path = Path(__file__).parent / "config.ini"

        # 加载配置文件
        try:
            config = load_ini(config_path)
        except Exception as e:
            print(f"[错误] 加载配置文件失败: {e}")
            return

        # 构建完整配置（包含路径处理）
        full_config = build_full_config(config, config_path)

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
            logger_name="spiders.ctr.scraper.run",
            default_log_filename="scraper.log",
            default_log_dir=log_dir,
        )

        # 初始化抓取任务模块 logger
        setup_logger_from_config(
            config=full_config,
            logger_name="spiders.ctr.scraper.task",
            default_log_filename="scraper.log",
            default_log_dir=log_dir,
        )

        # 初始化下载模块 logger
        setup_logger_from_config(
            config=full_config,
            logger_name="spiders.ctr.download.run",
            default_log_filename="download.log",
            default_log_dir=log_dir,
        )

        # 初始化下载任务模块 logger
        setup_logger_from_config(
            config=full_config,
            logger_name="spiders.ctr.download.task",
            default_log_filename="download.log",
            default_log_dir=log_dir,
        )

        # 初始化解析模块 logger
        setup_logger_from_config(
            config=full_config,
            logger_name="spiders.ctr.parser.run",
            default_log_filename="parser.log",
            default_log_dir=log_dir,
        )

        # 初始化解析任务模块 logger
        setup_logger_from_config(
            config=full_config,
            logger_name="spiders.ctr.parser.task",
            default_log_filename="parser.log",
            default_log_dir=log_dir,
        )

        # 初始化解析工具模块 logger
        setup_logger_from_config(
            config=full_config,
            logger_name="spiders.ctr.parser.utils",
            default_log_filename="parser.log",
            default_log_dir=log_dir,
        )

        # 执行任务
        _run(full_config)

    except KeyboardInterrupt:
        _stop_requested = True


if __name__ == "__main__":
    main()
