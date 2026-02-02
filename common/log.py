"""
日志处理公共库

提供统一的日志配置和管理功能，供所有 apps 子程序使用。
"""

import logging
from configparser import ConfigParser
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Optional

from common.constants import (
    LOG_APPEND_MODE,
    LOG_CLEAR_ALL,
    LOG_CONSOLE,
    LOG_DIR,
    LOG_ENCODING,
    LOG_FILE,
    LOG_LEVEL,
    LOG_SECTION,
    WORKER_LOG_FILENAME,
    WORKER_NAME,
)


@dataclass
class LogConfig:
    """日志配置"""

    """是否包含日志配置节点"""
    has_section: bool = False  # 是否包含日志配置节点

    """日志名称"""
    name: str = "app"  # 日志名称

    """日志级别"""
    level: str = "INFO"  # 日志级别

    """是否输出到控制台"""
    console: bool = True  # 是否输出到控制台

    """是否输出到文件"""
    file: bool = True  # 是否输出到文件

    """日志配置"""
    log_dir: str = ""  # 日志目录

    """日志文件名"""
    log_filename: str = "app.log"  # 日志文件名

    """日志文件编码"""
    encoding: str = "utf-8"  # 日志文件编码

    """文件处理器是否使用追加模式。默认为 False（覆盖模式）。"""
    append_mode: bool = False  # 文件处理器是否使用追加模式。默认为 False（覆盖模式）。

    """是否在恢复前清除所有现有的 handler。默认为 True。"""
    clear_all: bool = True  # 是否在恢复前清除所有现有的 handler。默认为 True。


def setup_logger_from_config(
    config: LogConfig,
) -> logging.Logger:
    """
    根据配置文件初始化日志对象。

    Args:
        config: ConfigParser 对象，已读取配置文件
        logger_name: logger 名称（通常是模块名，如 __name__）
        log_filename_override: 可选的日志文件名覆盖值。如果提供，将覆盖配置文件中的 log_filename。

    Returns:
        logging.Logger: 配置好的 logger 实例
    """
    logger = logging.getLogger(config.name)

    # 确保 logger 不会被重复配置
    if logger.handlers:
        return logger

    # 从配置文件读取日志配置并添加处理器
    if config.has_section:
        _add_handlers_from_config(logger, config)

    return logger


def _add_handlers_from_config(
    logger: logging.Logger,
    config: LogConfig,
) -> None:
    """
    根据配置文件为 logger 添加处理器（控制台和文件）。

    这是一个内部辅助函数，用于提取公共的处理器添加逻辑。

    Args:
        logger: 要处理的 logger 实例
        config: ConfigParser 对象，已读取配置文件
        append_mode: 文件处理器是否使用追加模式。默认为 False（覆盖模式）。
                    如果为 True，则使用追加模式，不会覆盖现有文件。
        log_filename_override: 可选的日志文件名覆盖值。如果提供，将覆盖配置文件中的 log_filename。
    """
    # 从配置文件读取日志配置
    if not config.has_section:
        return

    # 日志级别字符串到 logging 级别的映射
    level_map = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
        "CRITICAL": logging.CRITICAL,
    }

    # 获取日志级别
    level_str = config.level.upper()
    level = level_map.get(level_str, logging.INFO)

    # 设置日志级别
    logger.setLevel(level)

    # 日志格式
    format_str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"
    formatter = logging.Formatter(fmt=format_str, datefmt=date_format)

    # 控制台处理器
    console = config.console
    if console:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    # 文件处理器
    file = config.file
    if file:
        log_dir_str = config.log_dir
        # 如果提供了覆盖值，使用覆盖值；否则从配置文件读取
        if config.log_filename is not None:
            log_filename = config.log_filename

        encoding = config.encoding

        if log_dir_str:
            try:
                # 将字符串路径转换为 Path 对象
                log_dir = Path(log_dir_str)
                # 确保日志目录存在
                log_dir.mkdir(parents=True, exist_ok=True)

                # 日志文件路径（使用配置的 log_filename）
                log_file = log_dir / log_filename

                # 创建文件处理器（根据 append_mode 决定是覆盖还是追加）
                file_mode = "a" if config.append_mode else "w"
                file_handler = logging.FileHandler(log_file, mode=file_mode, encoding=encoding)
                file_handler.setLevel(level)
                file_handler.setFormatter(formatter)
                logger.addHandler(file_handler)
            except Exception as e:
                # 如果无法创建文件处理器，使用 print 输出错误信息
                print(f"警告: 无法创建日志文件: {e}")


def remove_console_handlers(logger: logging.Logger) -> None:
    """
    移除 logger 中的所有控制台处理器（StreamHandler），但保留文件处理器（FileHandler）。

    此函数用于在需要仅保留文件日志的场景中，移除控制台输出。
    例如：当使用 tqdm 显示进度条时，需要移除控制台日志以避免干扰进度条显示。

    注意：FileHandler 继承自 StreamHandler，所以需要明确排除 FileHandler。

    Args:
        logger: 要处理的 logger 实例
    """
    for handler in list(logger.handlers):
        if isinstance(handler, logging.StreamHandler) and not isinstance(handler, logging.FileHandler):
            logger.removeHandler(handler)


def restore_handlers_from_config(
    logger: logging.Logger,
    config: LogConfig,
) -> None:
    """
    根据配置文件恢复 logger 的 handler 设置。

    此函数用于在运行时根据配置重新设置 logger 的处理器。
    例如：在移除控制台处理器后，需要根据配置重新恢复所有 handler。

    Args:
        logger: 要处理的 logger 实例
        config: ConfigParser 对象，已读取配置文件
        clear_all: 是否在恢复前清除所有现有的 handler。默认为 True。
                   如果为 False，则只清除控制台和文件处理器，保留其他类型的 handler。
        log_filename_override: 可选的日志文件名覆盖值。如果提供，将覆盖配置文件中的 log_filename。
    """
    # 从配置文件读取日志配置
    if not config.has_section:
        return

    # 清除现有的 handler
    if config.clear_all:
        # 清除所有 handler
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
    else:
        # 只清除控制台和文件处理器
        for handler in list(logger.handlers):
            if isinstance(handler, (logging.StreamHandler, logging.FileHandler)):
                logger.removeHandler(handler)

    # 恢复时强制追加模式，避免覆盖已有日志（注释见上方）
    restore_config = replace(config, append_mode=True)
    _add_handlers_from_config(logger, restore_config)


def restore_handlers_form_section(
    logger: logging.Logger,
    config: ConfigParser,
    section: str,
) -> None:
    log_config = load_log_config(config, section)
    section = config.get(section, WORKER_NAME)
    filename = config.get(section, WORKER_LOG_FILENAME, fallback=f"{section}_log.log")
    log_config.log_filename = filename
    log_config.clear_all = False
    restore_handlers_from_config(logger, log_config)


def load_log_config(
    config: ConfigParser,
    section: Optional[str] = None,
    name: Optional[str] = None,
    log_filename: Optional[str] = "app.log",
) -> LogConfig:
    """
    从配置文件中获取日志配置
    """
    if name is None:
        name = __name__
    if section is not None:
        name = config.get(section, WORKER_NAME)
        log_filename = config.get(section, WORKER_LOG_FILENAME, fallback=f"{section}_log.log")
    try:
        log_config = LogConfig(
            has_section=config.has_section(LOG_SECTION),
            name=name,
            level=config.get(LOG_SECTION, LOG_LEVEL, fallback="INFO"),
            console=config.getboolean(LOG_SECTION, LOG_CONSOLE, fallback=True),
            file=config.getboolean(LOG_SECTION, LOG_FILE, fallback=True),
            log_dir=config.get(LOG_SECTION, LOG_DIR, fallback=""),
            log_filename=log_filename if log_filename is not None else "app.log",
            encoding=config.get(LOG_SECTION, LOG_ENCODING, fallback="utf-8"),
            append_mode=config.getboolean(LOG_SECTION, LOG_APPEND_MODE, fallback=False),
            clear_all=config.getboolean(LOG_SECTION, LOG_CLEAR_ALL, fallback=True),
        )
        return log_config
    except KeyError as exc:
        raise KeyError(f"{section}: 配置文件中缺少 {exc} 字段") from exc
    except Exception as exc:
        raise Exception(f"{section}: 获取日志对象失败: {exc}") from exc


def get_logger_from_config(
    config: ConfigParser,
    section: Optional[str] = None,
) -> logging.Logger:
    """
    从配置文件中获取日志对象
    """
    logger = logging.getLogger(__name__)

    try:
        log_config = load_log_config(config, section)
        logger = setup_logger_from_config(log_config)
    except Exception as exc:
        raise Exception(f"{section}: 获取日志对象失败: {exc}") from exc

    return logger
