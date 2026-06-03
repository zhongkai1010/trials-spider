"""配置文件加载."""

from __future__ import annotations

import configparser
from pathlib import Path

from common.constants import WORKER_NAME
from database.types import DatabaseConfig
from database.utils import load_database_config

__all__ = ["DatabaseConfig", "get_config_worker_name", "load_config", "load_database_config"]


def load_config(config_path: Path, encoding: str = "utf-8") -> configparser.ConfigParser:
    """从配置文件路径加载并解析为字典格式

    Args:
        config_path: 配置文件路径（相对路径或绝对路径）

    Returns:
        嵌套字典，格式为 {'section': {'key': value, ...}, ...}

    Example:
        >>> result = load_config_file_to_dict('config.ini')
        >>> print(result)
        {
            'log': {'level': 'INFO', 'log_dir': 'D:\\projects\\trials\\trials-spider\\logs'},
            'browser': {'headless': True}
        }
    """
    config = configparser.ConfigParser(interpolation=None)

    if not config_path.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    config.read(config_path, encoding=encoding)

    return config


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
