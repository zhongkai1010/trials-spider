"""公共日志工具模块

提供统一的日志配置功能，支持控制台和文件输出。
"""

import logging
from pathlib import Path
from typing import Dict, Optional

from common.file import get_full_path


def setup_logger(
    logger_name: str,
    log_dir: Optional[Path] = None,
    log_filename: str = "app.log",
    level: int = logging.INFO,
    format_str: Optional[str] = None,
    date_format: str = "%Y-%m-%d %H:%M:%S",
    console: bool = True,
    file: bool = True,
    encoding: str = "utf-8",
) -> logging.Logger:
    """
    配置 logger，支持控制台和文件输出

    Args:
        logger_name: logger 名称（通常是模块名，如 __name__）
        log_dir: 日志目录路径，如果为 None 则不创建文件输出
        log_filename: 日志文件名
        level: 日志级别，默认为 logging.INFO
        format_str: 日志格式字符串，如果为 None 则使用默认格式
        date_format: 日期格式字符串
        console: 是否输出到控制台
        file: 是否输出到文件
        encoding: 文件编码，默认为 utf-8

    Returns:
        logging.Logger: 配置好的 logger 实例

    Example:
        >>> logger = setup_logger(__name__, log_dir=Path("logs"), log_filename="app.log")
        >>> logger.info("这是一条日志")
    """
    logger = logging.getLogger(logger_name)

    # 确保 logger 不会被重复配置
    if logger.handlers:
        return logger

    # 设置日志级别
    logger.setLevel(level)

    # 默认日志格式
    if format_str is None:
        format_str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

    # 创建日志格式
    formatter = logging.Formatter(fmt=format_str, datefmt=date_format)

    # 控制台处理器
    if console:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    # 文件处理器
    if file and log_dir is not None:
        try:
            # 确保日志目录存在
            log_dir.mkdir(parents=True, exist_ok=True)

            # 日志文件路径
            log_file = log_dir / log_filename

            # 创建文件处理器（追加模式）
            file_handler = logging.FileHandler(log_file, encoding=encoding)
            file_handler.setLevel(level)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)

            # logger.info(f"日志文件已配置: {log_file}")
        except Exception as e:
            # 如果无法创建文件处理器，使用 print 输出错误信息
            print(f"警告: 无法创建日志文件: {e}")

    return logger


def setup_logger_from_config(
    config: Dict,
    logger_name: str,
    default_log_filename: str = "app.log",
    default_log_dir: Optional[Path] = None,
) -> logging.Logger:
    """
    根据配置字典初始化 logger

    Args:
        config: 配置字典，应包含 "log" 键，值为日志配置字典：
            - enabled: 是否启用日志（默认 True）
            - level: 日志级别（默认 INFO，可以是字符串或 int）
            - log_dir: 日志目录路径（可选，如果为空则使用 default_log_dir）
            - log_filename: 日志文件名（默认使用 default_log_filename）
            - console: 是否输出到控制台（默认 True）
            - file: 是否输出到文件（默认 True）
            - encoding: 文件编码（默认 utf-8）
        logger_name: logger 名称（通常是模块名，如 __name__）
        default_log_filename: 默认日志文件名
        default_log_dir: 默认日志目录（如果配置中未指定 log_dir）

    Returns:
        logging.Logger: 配置好的 logger 实例

    Example:
        >>> logger = setup_logger_from_config(
        ...     config={"log": {"enabled": True, "level": "INFO"}},
        ...     logger_name=__name__,
        ...     default_log_filename="scraper.log",
        ...     default_log_dir=Path("logs")
        ... )
    """
    log_config = config.get("log", {})

    # 如果未启用日志，返回一个基本的 logger
    if not log_config.get("enabled", True):
        return logging.getLogger(logger_name)

    # 获取日志目录
    log_dir_str = log_config.get("log_dir", "")
    if log_dir_str:
        # 使用配置的日志目录
        try:
            log_dir = get_full_path(log_dir_str)
        except ValueError:
            # 如果配置的路径无效，使用默认目录
            log_dir = default_log_dir
    else:
        # 使用默认日志目录
        log_dir = default_log_dir

    # 日志级别字符串到 logging 级别的映射
    level_map = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
        "CRITICAL": logging.CRITICAL,
    }

    # 获取日志级别
    level = log_config.get("level")
    if isinstance(level, str):
        level = level_map.get(level.upper(), logging.INFO)
    elif not isinstance(level, int):
        level = logging.INFO

    # 配置 logger
    # 优先使用传入的 default_log_filename（模块级别指定），如果未传入才使用配置中的 log_filename
    # 这样可以让不同模块使用不同的日志文件名，同时保持配置的灵活性
    if default_log_filename:
        log_filename = default_log_filename
    else:
        log_filename = log_config.get("log_filename", "app.log")

    return setup_logger(
        logger_name=logger_name,
        log_dir=log_dir,
        log_filename=log_filename,
        level=level,
        console=log_config.get("console", True),
        file=log_config.get("file", True),
        encoding=log_config.get("encoding", "utf-8"),
    )
