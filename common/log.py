"""日志处理公共库 (基于 loguru)。

提供统一的日志配置和管理功能，供所有 apps 子程序使用。
"""

from __future__ import annotations

import sys
from collections.abc import Generator
from configparser import ConfigParser
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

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
# Handler ID 追踪（按 logger name 管理，避免全局清理互相干扰）
# ---------------------------------------------------------------------------

_LOG_FORMAT = "{time:YYYY-MM-DD HH:mm:ss} - {extra[display_name]} - {level} - {message}"

# key: config.name → list[handler_id]
_NAME_HANDLER_IDS: dict[str, list[int]] = {}

# 当前活跃的控制台 handler ID（用于 remove_console_handlers）
_ACTIVE_CONSOLE_IDS: list[int] = []


class LoggingCompatibleLogger:
    """兼容 ``logging.Logger`` 的 ``%`` 格式化与 ``exc_info`` 参数。"""

    __slots__ = ("_logger",)

    def __init__(self, logger) -> None:
        self._logger = logger

    def bind(self, **kwargs):
        """绑定 loguru extra 字段并返回新的兼容包装器。"""
        return LoggingCompatibleLogger(self._logger.bind(**kwargs))

    def _format_message(self, msg: str, args: tuple[Any, ...]) -> str:
        if not args:
            return msg
        try:
            return msg % args
        except (TypeError, ValueError):
            return f"{msg} {args!r}"

    def _resolve_logger(self, exc_info: object, stacklevel: int):
        log = self._logger
        if stacklevel > 1:
            log = log.opt(depth=stacklevel - 1)
        if not exc_info:
            return log
        if exc_info is True:
            return log.opt(exception=True)
        if isinstance(exc_info, BaseException):
            return log.opt(exception=exc_info)
        return log.opt(exception=True)

    def _emit(self, method_name: str, msg: str, *args, **kwargs) -> None:
        exc_info = kwargs.pop("exc_info", None)
        kwargs.pop("stackinfo", None)
        stacklevel = kwargs.pop("stacklevel", 1)
        formatted = self._format_message(msg, args)
        target = self._resolve_logger(exc_info, stacklevel)
        getattr(target, method_name)(formatted, **kwargs)

    def trace(self, msg: str, *args, **kwargs) -> None:
        self._emit("trace", msg, *args, **kwargs)

    def debug(self, msg: str, *args, **kwargs) -> None:
        self._emit("debug", msg, *args, **kwargs)

    def info(self, msg: str, *args, **kwargs) -> None:
        self._emit("info", msg, *args, **kwargs)

    def success(self, msg: str, *args, **kwargs) -> None:
        self._emit("success", msg, *args, **kwargs)

    def warning(self, msg: str, *args, **kwargs) -> None:
        self._emit("warning", msg, *args, **kwargs)

    def error(self, msg: str, *args, **kwargs) -> None:
        self._emit("error", msg, *args, **kwargs)

    def critical(self, msg: str, *args, **kwargs) -> None:
        self._emit("critical", msg, *args, **kwargs)

    def exception(self, msg: str, *args, **kwargs) -> None:
        kwargs.setdefault("exc_info", True)
        self.error(msg, *args, **kwargs)

    def log(self, level: int | str, msg: str, *args, **kwargs) -> None:
        if isinstance(level, int):
            import logging

            level_name = logging.getLevelName(level).lower()
        else:
            level_name = str(level).lower()
        self._emit(level_name, msg, *args, **kwargs)


def _wrap_logger(logger):
    """将 loguru logger 包装为兼容 ``logging.Logger`` 调用风格的实例。"""
    if isinstance(logger, LoggingCompatibleLogger):
        return logger
    return LoggingCompatibleLogger(logger)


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
    display_name: str | None = None


# ---------------------------------------------------------------------------
# 内部辅助
# ---------------------------------------------------------------------------


def _remove_handlers_by_name(name: str) -> None:
    """仅移除指定 name 对应的 handler，不影响其他 logger 的输出。"""
    ids = _NAME_HANDLER_IDS.pop(name, [])
    for hid in ids:
        try:
            _loguru_logger.remove(hid)
        except ValueError:
            pass


def _remove_all_handlers() -> None:
    """移除所有已注册的 handler（仅用于首次初始化）。"""
    global _NAME_HANDLER_IDS, _ACTIVE_CONSOLE_IDS
    _loguru_logger.remove()
    _NAME_HANDLER_IDS.clear()
    _ACTIVE_CONSOLE_IDS.clear()


_CONSOLE_INITIALIZED = False


def _ensure_console_handler(config: LogConfig) -> None:
    """确保全局只有一条 stderr handler（避免 loguru 单一 sink 导致重复输出）。"""
    global _ACTIVE_CONSOLE_IDS, _CONSOLE_INITIALIZED
    if not config.console:
        return
    if _CONSOLE_INITIALIZED:
        return
    _CONSOLE_INITIALIZED = True
    fmt = _LOG_FORMAT
    hid = _loguru_logger.add(sys.stderr, format=fmt, level=config.level)
    _ACTIVE_CONSOLE_IDS.append(hid)


def _restore_console_handler(
    logger,
    *,
    config: ConfigParser | None = None,
    section: str | None = None,
    log_config: LogConfig | None = None,
) -> None:
    """恢复控制台 handler。

    由 ``tqdm_console_guard`` 调用，确保进度条结束后控制台输出恢复。
    """
    if log_config is not None:
        _ensure_console_handler(log_config)
        return

    if config is not None and section is not None:
        sec_config = load_log_config(config, section)
        _ensure_console_handler(sec_config)


# ---------------------------------------------------------------------------
# 公共 API
# ---------------------------------------------------------------------------


def setup_logger_from_config(config: LogConfig):
    """根据配置文件初始化 loguru logger。

    每个 logger name 拥有独立的 handler 组，互不干扰。

    Args:
        config: LogConfig 配置对象

    Returns:
        配置后的 logger 实例（兼容 ``logging.Logger`` 调用风格）。
    """
    name = config.name

    # 仅移除同名 logger 的旧 handler（重复初始化同一 logger 时生效）
    _remove_handlers_by_name(name)

    if not config.has_section:
        return _wrap_logger(_loguru_logger)

    fmt = _LOG_FORMAT
    ids: list[int] = []

    _ensure_console_handler(config)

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
        ids.append(hid)

    _NAME_HANDLER_IDS[name] = ids

    return _wrap_logger(_loguru_logger.bind(display_name=config.display_name or config.name))


def remove_console_handlers(logger) -> None:
    """移除所有控制台 handler（stderr sink），保留文件 handler。

    用于在需要仅保留文件日志的场景中（如 tqdm 进度条期间）。
    """
    global _ACTIVE_CONSOLE_IDS
    for hid in list(_ACTIVE_CONSOLE_IDS):
        try:
            _loguru_logger.remove(hid)
        except ValueError:
            pass
    _ACTIVE_CONSOLE_IDS.clear()


@contextmanager
def tqdm_console_guard(
    logger,
    *,
    config: ConfigParser | None = None,
    section: str | None = None,
    log_config: LogConfig | None = None,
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
    section: str | None = None,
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
        display_name: str | None = None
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
    section: str | None = None,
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
