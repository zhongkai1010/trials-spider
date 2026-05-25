"""
日志处理公共库

提供统一的日志配置和管理功能，供所有 apps 子程序使用。
"""

import logging
from configparser import ConfigParser
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Generator, Optional

from common.constants import (
    CONFIG_MAIN_NAME,
    CONFIG_MAIN_PREFIX,
    CONFIG_MAIN_SECTION,
    LOG_APPEND_MODE,
    LOG_CLEAR_ALL,
    LOG_CONSOLE,
    LOG_DIR,
    LOG_ENCODING,
    LOG_FILE,
    LOG_LEVEL,
    LOG_SECTION,
)


@dataclass
class LogConfig:
    """日志配置"""

    has_section: bool = False
    name: str = "app"
    level: str = "INFO"
    console: bool = True
    file: bool = True
    log_dir: str = ""
    log_filename: str = "app.log"
    encoding: str = "utf-8"
    append_mode: bool = False
    clear_all: bool = True
    display_name: Optional[str] = None


class _DisplayNameFilter(logging.Filter):
    """为 LogRecord 注入 display_name，供格式字符串 %(display_name)s 使用。"""

    def __init__(self, display_name: Optional[str] = None) -> None:
        super().__init__()
        self._display_name = display_name

    def filter(self, record: logging.LogRecord) -> bool:
        setattr(record, "display_name", self._display_name if self._display_name is not None else record.name)
        return True


def setup_logger_from_config(
    config: LogConfig,
) -> logging.Logger:
    """
    根据配置文件初始化日志对象。

    Args:
        config: LogConfig 配置对象

    Returns:
        logging.Logger: 配置好的 logger 实例
    """
    logger = logging.getLogger(config.name)

    if logger.handlers:
        return logger

    if config.has_section:
        _add_handlers_from_config(logger, config)

    return logger


def _add_handlers_from_config(
    logger: logging.Logger,
    config: LogConfig,
) -> None:
    """
    根据配置文件为 logger 添加处理器（控制台和文件）。
    """
    if not config.has_section:
        return

    level_map = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
        "CRITICAL": logging.CRITICAL,
    }

    level_str = config.level.upper()
    level = level_map.get(level_str, logging.INFO)
    logger.setLevel(level)

    format_str = "%(asctime)s - %(display_name)s - %(levelname)s - %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"
    formatter = logging.Formatter(fmt=format_str, datefmt=date_format)
    logger.addFilter(_DisplayNameFilter(config.display_name))

    if config.console:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    if config.file:
        log_dir_str = config.log_dir
        log_filename = config.log_filename
        encoding = config.encoding

        if log_dir_str:
            try:
                log_dir = Path(log_dir_str)
                date_subdir = datetime.now().strftime("%Y%m%d")
                log_dir_date = log_dir / date_subdir
                log_dir_date.mkdir(parents=True, exist_ok=True)
                log_file = log_dir_date / log_filename
                file_mode = "a" if config.append_mode else "w"
                file_handler = logging.FileHandler(log_file, mode=file_mode, encoding=encoding)
                file_handler.setLevel(level)
                file_handler.setFormatter(formatter)
                logger.addHandler(file_handler)
            except Exception as e:
                print(f"警告: 无法创建日志文件: {e}")


def remove_console_handlers(logger: logging.Logger) -> None:
    """
    移除 logger 中的所有控制台处理器（StreamHandler），但保留文件处理器（FileHandler）。

    用于在需要仅保留文件日志的场景中，移除控制台输出。
    """
    for handler in list(logger.handlers):
        if isinstance(handler, logging.StreamHandler) and not isinstance(handler, logging.FileHandler):
            logger.removeHandler(handler)


@contextmanager
def tqdm_console_guard(
    logger: logging.Logger,
    *,
    config: Optional[ConfigParser] = None,
    section: Optional[str] = None,
    log_config: Optional[LogConfig] = None,
) -> Generator[None, None, None]:
    """
    在 tqdm 进度条生命周期内移除控制台 handler，结束后恢复。

    BaseWorker 子类优先使用 ``BaseWorker.tqdm_console_guard()``；
    非 Worker 模块可传入 ``log_config``（如 synchronize）或 ``config`` + ``section``。
    """
    remove_console_handlers(logger)
    try:
        yield
    finally:
        _restore_console_handler(logger, config=config, section=section, log_config=log_config)


def _restore_console_handler(
    logger: logging.Logger,
    *,
    config: Optional[ConfigParser] = None,
    section: Optional[str] = None,
    log_config: Optional[LogConfig] = None,
) -> None:
    """仅恢复控制台 handler，不动文件 handler。

    由 ``tqdm_console_guard`` 调用，确保进度条结束后控制台输出恢复，
    同时保持日志文件不受影响。
    """
    if log_config is not None:
        _add_console_handler_from_config(logger, log_config)
        return

    if config is not None and section is not None:
        sec_config = load_log_config(config, section)
        _add_console_handler_from_config(logger, sec_config)


def _add_console_handler_from_config(logger: logging.Logger, config: LogConfig) -> None:
    """仅添加控制台 handler，不影响已有的文件 handler。"""
    if not config.console:
        return

    level_map = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
        "CRITICAL": logging.CRITICAL,
    }
    level = level_map.get(config.level.upper(), logging.INFO)

    format_str = "%(asctime)s - %(display_name)s - %(levelname)s - %(message)s"
    date_format = "%Y-%m-%d %H:%M:%S"
    formatter = logging.Formatter(fmt=format_str, datefmt=date_format)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)


def load_log_config(
    config: ConfigParser,
    section: Optional[str] = None,
) -> LogConfig:
    """
    从配置文件中获取日志配置
    """
    try:
        name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback="app")
        prefix = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_PREFIX, fallback="")
        if not name or not name.strip():
            raise ValueError("name 不能为空或空字符串")
        if not prefix or not prefix.strip():
            raise ValueError("prefix 不能为空或空字符串")
        log_filename = f"{prefix}.log"
        logger_name = name.strip()
        display_name: Optional[str] = None
        if section is not None:
            log_filename = f"{prefix}_{section}.log"
            logger_name = f"{logger_name}_{section}"
            display_name = name.strip()
        return LogConfig(
            has_section=config.has_section(LOG_SECTION),
            name=logger_name,
            display_name=display_name,
            level=config.get(LOG_SECTION, LOG_LEVEL, fallback="INFO"),
            console=config.getboolean(LOG_SECTION, LOG_CONSOLE, fallback=True),
            file=config.getboolean(LOG_SECTION, LOG_FILE, fallback=True),
            log_dir=config.get(LOG_SECTION, LOG_DIR, fallback=""),
            log_filename=log_filename,
            encoding=config.get(LOG_SECTION, LOG_ENCODING, fallback="utf-8"),
            append_mode=config.getboolean(LOG_SECTION, LOG_APPEND_MODE, fallback=False),
            clear_all=config.getboolean(LOG_SECTION, LOG_CLEAR_ALL, fallback=True),
        )
    except Exception as exc:
        raise Exception(f"{section}: 获取日志对象失败: {exc}") from exc


def get_logger_from_config(
    config: ConfigParser,
    section: Optional[str] = None,
) -> logging.Logger:
    """
    从配置文件中获取日志对象
    """
    try:
        log_config = load_log_config(config, section)
        logger = setup_logger_from_config(log_config)
    except Exception as exc:
        raise Exception(f"{section}: 获取日志对象失败: {exc}") from exc
    return logger


def log_division(logger: logging.Logger, char: str = "-", length: int = 60):
    """记录分隔线"""
    logger.info(char * length)
