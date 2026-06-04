"""日志（loguru）。

两条入口，职责分离：

- ``setup_app_logger(config)`` — ``apps/*/main.py`` 应用编排（写 ``{prefix}.log``）
- ``setup_worker_logger(config, section)`` — Worker 单跑（``BaseWorker.load_runtime``）或 main 循环内（写 ``{prefix}_{section}.log``）

文件 sink 按 ``log_target`` 隔离，避免多 worker 日志串台。
"""

from __future__ import annotations

import re
import sys
import threading
from collections.abc import Generator
from configparser import ConfigParser
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from loguru import logger as _loguru

from common.constants import (
    CONFIG_MAIN_NAME,
    CONFIG_MAIN_PREFIX,
    CONFIG_MAIN_SECTION,
    LOG_APPEND_MODE,
    LOG_CONSOLE,
    LOG_DIR,
    LOG_ENCODING,
    LOG_FILE,
    LOG_LEVEL,
    LOG_SECTION,
)

_PRINTF_RE = re.compile(r'%[#0\-+ ]*[\d.]*[sdboxXeEfFgG%]')


class Logger:
    """loguru 封装，兼容 ``logging.Logger`` 风格的 ``%`` 格式化与 ``exc_info``。

    消息含 ``%s`` / ``%d`` 等 printf 占位符时按 printf 规则格式化；
    否则将额外参数交给 loguru 的 ``{}`` 占位。
    """

    __slots__ = ("_logger",)

    def __init__(self, logger: Any) -> None:
        """包装 loguru 绑定实例。

        Args:
            logger: ``loguru.Logger`` 或已 ``bind`` 的子实例。
        """
        self._logger = logger

    def bind(self, **kwargs: Any) -> Logger:
        """绑定 extra 字段并返回新的 ``Logger``。

        Args:
            **kwargs: 透传给 ``loguru.Logger.bind`` 的 extra 字段。

        Returns:
            绑定后的新 ``Logger`` 实例。
        """
        return Logger(self._logger.bind(**kwargs))

    def _format_message(self, msg: str, args: tuple[Any, ...]) -> str:
        """将 ``msg % args`` 格式化为最终字符串。"""
        if not args:
            return msg
        try:
            return msg % args
        except (TypeError, ValueError):
            return f"{msg} {args!r}"

    def _resolve_logger(self, exc_info: object, stacklevel: int) -> Any:
        """按 ``exc_info`` / ``stacklevel`` 选择实际写入的 loguru 实例。"""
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

    def _emit(self, method_name: str, msg: str, *args: Any, **kwargs: Any) -> None:
        """统一分发到 loguru 对应级别方法。"""
        exc_info = kwargs.pop("exc_info", None)
        kwargs.pop("stackinfo", None)
        stacklevel = kwargs.pop("stacklevel", 1)
        target = self._resolve_logger(exc_info, stacklevel + 1)
        if args and _PRINTF_RE.search(msg):
            msg = self._format_message(msg, args)
            getattr(target, method_name)(msg, **kwargs)
        elif args:
            getattr(target, method_name)(msg, *args, **kwargs)
        else:
            getattr(target, method_name)(msg, **kwargs)

    def trace(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """记录 TRACE 级别日志。"""
        self._emit("trace", msg, *args, **kwargs)

    def debug(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """记录 DEBUG 级别日志。"""
        self._emit("debug", msg, *args, **kwargs)

    def info(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """记录 INFO 级别日志。"""
        self._emit("info", msg, *args, **kwargs)

    def success(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """记录 SUCCESS 级别日志。"""
        self._emit("success", msg, *args, **kwargs)

    def warning(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """记录 WARNING 级别日志。"""
        self._emit("warning", msg, *args, **kwargs)

    def error(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """记录 ERROR 级别日志；``exc_info=True`` 时附带异常栈。"""
        self._emit("error", msg, *args, **kwargs)

    def critical(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """记录 CRITICAL 级别日志。"""
        self._emit("critical", msg, *args, **kwargs)

    def exception(self, msg: str, *args: Any, **kwargs: Any) -> None:
        """记录 ERROR 并自动附带当前异常栈（等同 ``exc_info=True``）。"""
        kwargs.setdefault("exc_info", True)
        self.error(msg, *args, **kwargs)

    def log(self, level: int | str, msg: str, *args: Any, **kwargs: Any) -> None:
        """按指定级别记录日志。

        Args:
            level: 级别名（``"info"``）或 ``logging`` 模块整型常量。
            msg: 消息模板。
            *args: 格式化参数。
            **kwargs: 透传 ``exc_info`` 等关键字参数。
        """
        if isinstance(level, int):
            import logging

            level_name = logging.getLevelName(level).lower()
        else:
            level_name = str(level).lower()
        self._emit(level_name, msg, *args, **kwargs)


@dataclass
class LogConfig:
    """从 ``config.ini`` 的 ``[log]`` 节解析出的日志配置。"""

    name: str  # 内部标识，与 ``log_target`` 相同
    level: str  # 日志级别，如 INFO
    console: bool  # 是否输出到 stderr
    file: bool  # 是否写入文件
    log_dir: str  # 日志根目录（按日期分子目录）
    log_filename: str  # 日志文件名，如 cde_accept.log
    encoding: str  # 文件编码
    append_mode: bool  # True 追加，False 覆盖
    display_name: str  # 日志行中显示的应用名
    log_target: str  # 文件 sink 路由键，隔离多 logger


class _Sinks:
    """进程内 loguru sink 注册表。

    控制台全局仅一份；文件 sink 按 ``log_target`` 各注册一份，并用 filter 隔离写入。
    """

    _FORMAT = "{time:YYYY-MM-DD HH:mm:ss} - {thread.name} - {extra[display_name]} - {level} - {message}"
    _console_id: int | None = None
    _file_ids: dict[str, int] = {}
    _default_removed = False
    _lock = threading.Lock()

    @classmethod
    def install(cls, cfg: LogConfig) -> Logger:
        """注册控制台与文件 sink，返回绑定 ``log_target`` 的 ``Logger``。

        Args:
            cfg: 已解析的日志配置。

        Returns:
            可用于写日志的 ``Logger`` 实例。

        Raises:
            ValueError: 启用文件日志但 ``log_dir`` 为空。
        """
        if not cfg.log_dir and cfg.file:
            raise ValueError("log_dir 未配置")
        cls._ensure_console(cfg.level, cfg.console)
        cls._ensure_file(cfg)
        return Logger(
            _loguru.bind(display_name=cfg.display_name, log_target=cfg.log_target),
        )

    @classmethod
    def _ensure_console(cls, level: str, enabled: bool) -> None:
        """确保存在且仅存在一条自定义 stderr sink。"""
        if not enabled or cls._console_id is not None:
            return
        with cls._lock:
            if cls._console_id is not None:
                return
            cls._drop_loguru_default()
            cls._console_id = _loguru.add(sys.stderr, format=cls._FORMAT, level=level)

    @classmethod
    def remove_console(cls) -> None:
        """移除 stderr sink（tqdm 期间避免与进度条争抢输出）。"""
        with cls._lock:
            if cls._console_id is None:
                return
            try:
                _loguru.remove(cls._console_id)
            except ValueError:
                pass
            cls._console_id = None

    @classmethod
    def _ensure_file(cls, cfg: LogConfig) -> None:
        """为 ``cfg.log_target`` 注册或替换文件 sink（``logs/YYYYMMDD/`` 下）。"""
        if not cfg.file or not cfg.log_dir:
            return
        target = cfg.log_target
        with cls._lock:
            old_id = cls._file_ids.pop(target, None)
        if old_id is not None:
            try:
                _loguru.remove(old_id)
            except ValueError:
                pass
        log_dir = Path(cfg.log_dir) / datetime.now().strftime("%Y%m%d")
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / cfg.log_filename
        mode = "a" if cfg.append_mode else "w"

        def _file_filter(record: dict, *, t: str = target) -> bool:
            return record["extra"].get("log_target") == t

        with cls._lock:
            cls._file_ids[target] = _loguru.add(
                str(log_file),
                format=cls._FORMAT,
                level=cfg.level,
                encoding=cfg.encoding,
                mode=mode,
                filter=_file_filter,
            )

    @classmethod
    def _drop_loguru_default(cls) -> None:
        """移除 loguru 导入时自带的默认 stderr handler（id=0）。"""
        if cls._default_removed:
            return
        cls._default_removed = True
        try:
            _loguru.remove(0)
        except ValueError:
            pass


def load_log_config(config: ConfigParser, section: str | None = None) -> LogConfig:
    """从 ``config.ini`` 解析日志配置。

    Args:
        config: 已加载的配置对象。
        section: Worker 配置节名；``None`` 表示应用级（``{prefix}.log``）。

    Returns:
        解析后的 ``LogConfig``。

    Raises:
        ValueError: ``[main]`` / ``[log]`` 缺失或字段无效。
    """
    try:
        app_name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback="app").strip()
        prefix = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_PREFIX, fallback="").strip()
        if not app_name:
            raise ValueError("name 不能为空")
        if not prefix:
            raise ValueError("prefix 不能为空")

        if section is None:
            log_filename = f"{prefix}.log"
            log_target = app_name
            display_name = app_name
        else:
            log_filename = f"{prefix}_{section}.log"
            log_target = f"{app_name}_{section}"
            display_name = app_name

        if not config.has_section(LOG_SECTION):
            raise ValueError(f"缺少 [{LOG_SECTION}] 配置节")

        return LogConfig(
            name=log_target,
            level=config.get(LOG_SECTION, LOG_LEVEL, fallback="INFO"),
            console=config.getboolean(LOG_SECTION, LOG_CONSOLE, fallback=True),
            file=config.getboolean(LOG_SECTION, LOG_FILE, fallback=True),
            log_dir=config.get(LOG_SECTION, LOG_DIR, fallback=""),
            log_filename=log_filename,
            encoding=config.get(LOG_SECTION, LOG_ENCODING, fallback="utf-8"),
            append_mode=config.getboolean(LOG_SECTION, LOG_APPEND_MODE, fallback=True),
            display_name=display_name,
            log_target=log_target,
        )
    except Exception as exc:
        label = section or "app"
        raise ValueError(f"{label}: 日志配置无效: {exc}") from exc


def setup_app_logger(config: ConfigParser) -> Logger:
    """应用编排入口：``apps/*/main.py`` 调用。

    Args:
        config: 应用 ``config.ini``。

    Returns:
        绑定应用 ``log_target`` 的 logger，文件为 ``{prefix}.log``。
    """
    return _Sinks.install(load_log_config(config, section=None))


def setup_worker_logger(config: ConfigParser, section: str) -> Logger:
    """Worker 入口：单跑或 main 循环内调用。

    Args:
        config: 应用 ``config.ini``。
        section: Worker 配置节名（如 ``accept``）。

    Returns:
        绑定 worker ``log_target`` 的 logger，文件为 ``{prefix}_{section}.log``。

    Raises:
        ValueError: ``section`` 为空。
    """
    if not section or not section.strip():
        raise ValueError("section 不能为空")
    return _Sinks.install(load_log_config(config, section=section.strip()))


@contextmanager
def tqdm_console_guard(log_config: LogConfig) -> Generator[None, None, None]:
    """tqdm 进度条生命周期内关闭控制台输出，结束后按配置恢复。

    Args:
        log_config: 当前 worker 的日志配置（通常来自 ``load_log_config``）。

    Yields:
        None；进入上下文后 stderr 日志暂停，退出后恢复。
    """
    _Sinks.remove_console()
    try:
        yield
    finally:
        _Sinks._ensure_console(log_config.level, log_config.console)
