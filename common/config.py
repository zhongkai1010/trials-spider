"""配置文件加载."""

from __future__ import annotations

import configparser
from multiprocessing import cpu_count
from pathlib import Path
from typing import overload

from common.constants import (
    CONFIG_MAIN_FALLBACK_NAME,
    CONFIG_MAIN_NAME,
    CONFIG_MAIN_SECTION,
    WORKER_ENABLED,
    WORKER_NAME,
)
from database.types import DatabaseConfig
from database.utils import load_database_config

__all__ = [
    "DatabaseConfig",
    "get_app_name",
    "get_config_worker_name",
    "get_worker_display_name",
    "is_worker_enabled",
    "load_config",
    "load_database_config",
    "load_thread_count",
]


def load_config(config_path: Path, encoding: str = "utf-8-sig") -> configparser.ConfigParser:
    """从配置文件路径加载并解析为 ``ConfigParser`` 对象。

    Args:
        config_path: 配置文件路径（相对路径或绝对路径）。
        encoding: 文件编码，默认 ``utf-8-sig``（兼容带 BOM 的 UTF-8 文件）。

    Returns:
        已读取配置内容的 ``configparser.ConfigParser`` 实例，
        可通过 ``config.get(section, key)`` 等方法访问。

    Raises:
        FileNotFoundError: 配置文件不存在时抛出。
    """
    config = configparser.ConfigParser(interpolation=None)

    if not config_path.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    config.read(config_path, encoding=encoding)

    return config


def get_app_name(config: configparser.ConfigParser) -> str:
    """从 ``[main]`` 节读取应用显示名称。

    Args:
        config: 配置文件对象。

    Returns:
        应用名称；缺省为 ``CONFIG_MAIN_FALLBACK_NAME``。
    """
    name = config.get(CONFIG_MAIN_SECTION, CONFIG_MAIN_NAME, fallback=CONFIG_MAIN_FALLBACK_NAME).strip()
    return name or CONFIG_MAIN_FALLBACK_NAME


def get_worker_display_name(
    config: configparser.ConfigParser,
    section: str,
    *,
    fallback: str | None = None,
) -> str:
    """从 worker 配置节读取显示名称。

    Args:
        config: 配置文件对象。
        section: Worker 配置节名。
        fallback: 缺省名称；为 None 时使用 ``section``。

    Returns:
        Worker 显示名称。
    """
    return config.get(section, WORKER_NAME, fallback=fallback or section)


def is_worker_enabled(
    config: configparser.ConfigParser,
    section: str,
    *,
    default: bool = True,
) -> bool:
    """判断 worker 配置节是否启用。

    Args:
        config: 配置文件对象。
        section: Worker 配置节名。
        default: ``enabled`` 缺失时的默认值。

    Returns:
        是否启用该 Worker。
    """
    return config.getboolean(section, WORKER_ENABLED, fallback=default)


def get_config_worker_name(section: str, config: configparser.ConfigParser) -> str:
    """从配置文件中获取 worker 名称

    Args:
        section: 配置节点名称
        config: 配置文件对象

    Returns:
        worker 名称
    """
    if not config.has_section(section):
        raise ValueError(f"配置文件中缺少 {section} 节点")

    name = config.get(section, WORKER_NAME, fallback="")
    if not name or not name.strip():
        raise ValueError(f"配置文件{section}节点,缺少{WORKER_NAME}字段")

    return name


@overload
def load_thread_count(
    config: configparser.ConfigParser,
    section: str,
    *,
    allow_none: bool = False,
) -> int: ...


@overload
def load_thread_count(
    config: configparser.ConfigParser,
    section: str,
    *,
    allow_none: bool = True,
) -> int | None: ...


def load_thread_count(
    config: configparser.ConfigParser,
    section: str,
    *,
    allow_none: bool = False,
) -> int | None:
    """从 config.ini 的指定 section 加载 thread_count。

    Args:
        config: 配置解析器。
        section: 配置节名。
        allow_none: 为 True 时返回 ``int | None``（None 表示自动）；
            为 False 时返回 ``int``（None 时使用 CPU 核数）。

    Returns:
        线程数；allow_none=True 且配置为 None 时返回 None，否则返回至少为 1 的 int。
    """
    raw = config.get(section, "thread_count", fallback="None")
    if raw is None or raw.strip().lower() == "none":
        return None if allow_none else max(1, cpu_count() or 1)
    return max(1, int(raw))
