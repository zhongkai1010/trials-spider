"""日志（loguru）。

两条入口，职责分离：

- ``setup_app_logger(config)`` — ``apps/*/main.py`` 应用编排（写 ``{prefix}.log``）
- ``setup_worker_logger(config, section)`` — Worker 单跑（``BaseWorker.load_runtime``）或 main 循环内（写 ``{prefix}_{section}.log``）

文件 sink 按 ``log_target`` 隔离，避免多 worker 日志串台。
"""

from __future__ import annotations

import sys
import threading
from collections.abc import Generator
from configparser import ConfigParser
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from loguru import logger as _loguru

from common.constants import (
    CONFIG_MAIN_FALLBACK_NAME,
    CONFIG_MAIN_NAME,
    CONFIG_MAIN_PREFIX,
    CONFIG_MAIN_SECTION,
    LOG_APPEND_MODE,
    LOG_COLORIZE,
    LOG_CONSOLE,
    LOG_DIR,
    LOG_ENCODING,
    LOG_FILE,
    LOG_LEVEL,
    LOG_SECTION,
    WORKER_LOG_FILENAME,
)

# 类型别名：对外暴露，保持 Logger 兼容
Logger = type(_loguru)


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
    colorize: bool = True  # 控制台是否启用 markup 颜色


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
        cls._ensure_console(cfg.level, cfg.console, cfg.colorize)
        cls._ensure_file(cfg)
        logger = _loguru
        if cfg.colorize:
            logger = logger.opt(colors=True)
        return logger.bind(display_name=cfg.display_name, log_target=cfg.log_target)

    @classmethod
    def _ensure_console(cls, level: str, enabled: bool, colorize: bool = True) -> None:
        """确保存在且仅存在一条自定义 stderr sink。"""
        if not enabled or cls._console_id is not None:
            return
        with cls._lock:
            if cls._console_id is not None:
                return
            cls._drop_loguru_default()
            _loguru.configure(extra={"display_name": "system", "log_target": "system"})
            if sys.stderr is not None:
                cls._console_id = _loguru.add(sys.stderr, format=cls._FORMAT, level=level, colorize=colorize)
            else:
                cls._console_id = -1  # pythonw 无控制台，占位避免重复尝试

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
        app_name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback=CONFIG_MAIN_FALLBACK_NAME).strip()
        prefix = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_PREFIX, fallback="").strip()
        if not app_name:
            raise ValueError("name 不能为空")
        if not prefix:
            raise ValueError("prefix 不能为空")

        if section is None:
            # 应用编排日志固定为 {prefix}.log，与 [log] 节 log_filename 解耦
            log_filename = f"{prefix}.log"
            log_target = app_name
            display_name = app_name
        else:
            log_filename = config.get(
                section,
                WORKER_LOG_FILENAME,
                fallback=f"{prefix}_{section}.log",
            )
            log_target = f"{app_name}_{section}"
            display_name = app_name

        if not config.has_section(LOG_SECTION):
            raise ValueError(f"缺少 [{LOG_SECTION}] 配置节")

        return LogConfig(
            name=log_target,
            level=config.get(LOG_SECTION, LOG_LEVEL, fallback="INFO"),
            console=config.getboolean(LOG_SECTION, LOG_CONSOLE, fallback=True),
            colorize=config.getboolean(LOG_SECTION, LOG_COLORIZE, fallback=True),
            file=config.getboolean(LOG_SECTION, LOG_FILE, fallback=True),
            log_dir=config.get(LOG_SECTION, LOG_DIR, fallback=""),
            log_filename=log_filename,
            encoding=config.get(LOG_SECTION, LOG_ENCODING, fallback="utf-8"),
            append_mode=config.getboolean(LOG_SECTION, LOG_APPEND_MODE, fallback=False),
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


def close_file_sink(log_target: str) -> None:
    """关闭并移除指定 ``log_target`` 的文件 sink，确保日志落盘。

    Args:
        log_target: ``load_log_config`` 返回的 ``LogConfig.log_target``。
    """
    if not log_target or not log_target.strip():
        return
    target = log_target.strip()
    with _Sinks._lock:
        old_id = _Sinks._file_ids.pop(target, None)
    if old_id is not None:
        try:
            _loguru.remove(old_id)
        except ValueError:
            pass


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
        _Sinks._ensure_console(log_config.level, log_config.console, log_config.colorize)
