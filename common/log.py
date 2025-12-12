"""
日志处理公共库

提供统一的日志配置和管理功能，供所有 apps 子程序使用。
"""

import configparser
import logging
from pathlib import Path


def _add_handlers_from_config(
    logger: logging.Logger, config: configparser.ConfigParser, append_mode: bool = False
) -> None:
    """
    根据配置文件为 logger 添加处理器（控制台和文件）。

    这是一个内部辅助函数，用于提取公共的处理器添加逻辑。

    Args:
        logger: 要处理的 logger 实例
        config: ConfigParser 对象，已读取配置文件
        append_mode: 文件处理器是否使用追加模式。默认为 False（覆盖模式）。
                    如果为 True，则使用追加模式，不会覆盖现有文件。
    """
    # 从配置文件读取日志配置
    if not config.has_section("log"):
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
    level_str = config.get("log", "level", fallback="INFO").upper()
    level = level_map.get(level_str, logging.INFO)

    # 设置日志级别
    logger.setLevel(level)

    # 日志格式
    format_str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"
    formatter = logging.Formatter(fmt=format_str, datefmt=date_format)

    # 控制台处理器
    console = config.getboolean("log", "console", fallback=True)
    if console:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    # 文件处理器
    file = config.getboolean("log", "file", fallback=True)
    if file:
        log_dir_str = config.get("log", "log_dir", fallback="")
        log_filename = config.get("log", "log_filename", fallback="app.log")
        encoding = config.get("log", "encoding", fallback="utf-8")

        if log_dir_str:
            try:
                # 将字符串路径转换为 Path 对象
                log_dir = Path(log_dir_str)
                # 确保日志目录存在
                log_dir.mkdir(parents=True, exist_ok=True)

                # 日志文件路径（使用配置的 log_filename）
                log_file = log_dir / log_filename

                # 创建文件处理器（根据 append_mode 决定是覆盖还是追加）
                file_mode = "a" if append_mode else "w"
                file_handler = logging.FileHandler(
                    log_file, mode=file_mode, encoding=encoding
                )
                file_handler.setLevel(level)
                file_handler.setFormatter(formatter)
                logger.addHandler(file_handler)
            except Exception as e:
                # 如果无法创建文件处理器，使用 print 输出错误信息
                print(f"警告: 无法创建日志文件: {e}")


def setup_logger_from_config(
    config: configparser.ConfigParser, logger_name: str
) -> logging.Logger:
    """
    根据配置文件初始化日志对象。

    Args:
        config: ConfigParser 对象，已读取配置文件
        logger_name: logger 名称（通常是模块名，如 __name__）

    Returns:
        logging.Logger: 配置好的 logger 实例
    """
    logger = logging.getLogger(logger_name)

    # 确保 logger 不会被重复配置
    if logger.handlers:
        return logger

    # 从配置文件读取日志配置并添加处理器
    if config.has_section("log"):
        _add_handlers_from_config(logger, config)

    return logger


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
        if isinstance(handler, logging.StreamHandler) and not isinstance(
            handler, logging.FileHandler
        ):
            logger.removeHandler(handler)


def restore_handlers_from_config(
    logger: logging.Logger, config: configparser.ConfigParser, clear_all: bool = True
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
    """
    # 从配置文件读取日志配置
    if not config.has_section("log"):
        return

    # 清除现有的 handler
    if clear_all:
        # 清除所有 handler
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
    else:
        # 只清除控制台和文件处理器
        for handler in list(logger.handlers):
            if isinstance(handler, (logging.StreamHandler, logging.FileHandler)):
                logger.removeHandler(handler)

    # 根据配置添加处理器（恢复时使用追加模式，避免覆盖已有日志）
    _add_handlers_from_config(logger, config, append_mode=True)
