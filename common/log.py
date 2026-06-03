"""日志处理公共库 (基于 loguru)。

提供统一的日志配置和管理功能，供所有 apps 子程序使用。
"""

from __future__ import annotations

import sys
from configparser import ConfigParser
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Generator, Optional

from loguru import logger as _loguru_logger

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

# ---------------------------------------------------------------------------
# Handler ID 追踪（用于 tqdm_console_guard 控制台输出切换）
# ---------------------------------------------------------------------------

_CONSOLE_HANDLER_IDS: list[int] = []
_FILE_HANDLER_IDS: list[int] = []


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# 内部辅助
# ---------------------------------------------------------------------------


def _clear_all_handlers() -> None:
    """移除所有已注册的 loguru handler。"""
    global _CONSOLE_HANDLER_IDS, _FILE_HANDLER_IDS
    for hid in _CONSOLE_HANDLER_IDS + _FILE_HANDLER_IDS:
        try:
            _loguru_logger.remove(hid)
        except ValueError:
            pass
    _CONSOLE_HANDLER_IDS.clear()
    _FILE_HANDLER_IDS.clear()


def _add_console_handler_from_config(config: LogConfig) -> None:
    """仅添加控制台 handler（stderr sink），不影响已有的文件 handler。"""
    global _CONSOLE_HANDLER_IDS
    if not config.console:
        return

    fmt = "{time:YYYY-MM-DD HH:mm:ss} - {extra[display_name]} - {level} - {message}\n"
    hid = _loguru_logger.add(sys.stderr, format=fmt, level=config.level)
    _CONSOLE_HANDLER_IDS.append(hid)


def _restore_console_handler(
    logger,
    *,
    config: Optional[ConfigParser] = None,
    section: Optional[str] = None,
    log_config: Optional[LogConfig] = None,
) -> None:
    """恢复控制台 handler。

    由 ``tqdm_console_guard`` 调用，确保进度条结束后控制台输出恢复。
    """
    if log_config is not None:
        _add_console_handler_from_config(log_config)
        return

    if config is not None and section is not None:
        sec_config = load_log_config(config, section)
        _add_console_handler_from_config(sec_config)


# ---------------------------------------------------------------------------
# 公共 API
# ---------------------------------------------------------------------------


def setup_logger_from_config(config: LogConfig):
    """根据配置文件初始化 loguru logger。

    Args:
        config: LogConfig 配置对象

    Returns:
        配置后的 logger 实例（兼容 ``logging.Logger`` 调用风格）。
    """
    _clear_all_handlers()

    if not config.has_section:
        return _loguru_logger

    fmt = "{time:YYYY-MM-DD HH:mm:ss} - {extra[display_name]} - {level} - {message}\n"

    if config.console:
        hid = _loguru_logger.add(sys.stderr, format=fmt, level=config.level)
        _CONSOLE_HANDLER_IDS.append(hid)

    if config.file and config.log_dir:
        log_dir = Path(config.log_dir)
        date_subdir = log_dir / datetime.now().strftime("%Y%m%d")
        date_subdir.mkdir(parents=True, exist_ok=True)
        log_file = date_subdir / config.log_filename
        mode = "a" if config.append_mode else "w"
        hid = _loguru_logger.add(
            str(log_file),
            format=fmt,
            level=config.level,
            encoding=config.encoding,
            mode=mode,
        )
        _FILE_HANDLER_IDS.append(hid)

    return _loguru_logger.bind(display_name=config.display_name or config.name)


def remove_console_handlers(logger) -> None:
    """移除所有控制台 handler（stderr sink），保留文件 handler。

    用于在需要仅保留文件日志的场景中。
    """
    global _CONSOLE_HANDLER_IDS
    for hid in list(_CONSOLE_HANDLER_IDS):
        try:
            _loguru_logger.remove(hid)
        except ValueError:
            pass
    _CONSOLE_HANDLER_IDS.clear()


@contextmanager
def tqdm_console_guard(
    logger,
    *,
    config: Optional[ConfigParser] = None,
    section: Optional[str] = None,
    log_config: Optional[LogConfig] = None,
) -> Generator[None, None, None]:
    """在 tqdm 进度条生命周期内移除控制台 handler，结束后恢复。

    BaseWorker 子类优先使用 ``BaseWorker.tqdm_console_guard()``；
    非 Worker 模块可传入 ``log_config``（如 synchronize）或 ``config`` + ``section``。
    """
    remove_console_handlers(logger)
    try:
        yield
    finally:
        _restore_console_handler(logger, config=config, section=section, log_config=log_config)


def load_log_config(
    config: ConfigParser,
    section: Optional[str] = None,
) -> LogConfig:
    """从配置文件中解析日志配置。

    Args:
        config: 配置文件对象
        section: 配置节点名称

    Returns:
        LogConfig: 解析后的日志配置数据。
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
):
    """从配置文件中获取日志对象。

    Args:
        config: 配置文件对象
        section: 配置节点名称

    Returns:
        配置好的 logger 实例（兼容 ``logging.Logger`` 调用风格）。
    """
    try:
        log_config = load_log_config(config, section)
        logger = setup_logger_from_config(log_config)
    except Exception as exc:
        raise Exception(f"{section}: 获取日志对象失败: {exc}") from exc
    return logger


def log_division(logger, char: str = "-", length: int = 60):
    """记录分隔线。

    Args:
        logger: 日志对象
        char: 分隔字符
        length: 分隔线长度
    """
    logger.info(char * length)
