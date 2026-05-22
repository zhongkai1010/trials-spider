"""配置文件加载与数据库配置。"""

from __future__ import annotations

import configparser
import logging
from configparser import ConfigParser
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from common.constants import (
    DATABASE_BUSY_TIMEOUT_MS,
    DATABASE_CREATE_IF_NOT_EXISTS,
    DATABASE_DB_MAX_RETRIES,
    DATABASE_DB_RETRY_DELAY,
    DATABASE_PATH,
    DATABASE_SECTION,
    DATABASE_USE_WAL_MODE,
    WORKER_NAME,
)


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
            'log': {'level': 'INFO', 'log_dir': 'D:\\projects\\trials-spider\\logs'},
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


@dataclass
class DatabaseConfig:
    """数据库配置"""

    database_path: str = ""
    create_if_not_exists: bool = True
    use_wal_mode: bool = True
    busy_timeout_ms: int = 30000
    db_max_retries: int = 5
    db_retry_delay: float = 0.3


def load_database_config(config: ConfigParser, logger: Optional[logging.Logger] = None) -> DatabaseConfig:
    """从配置文件中加载数据库配置."""
    database_config = DatabaseConfig()
    database_config.database_path = config.get(DATABASE_SECTION, DATABASE_PATH, fallback="")
    database_config.create_if_not_exists = config.getboolean(
        DATABASE_SECTION, DATABASE_CREATE_IF_NOT_EXISTS, fallback=True
    )
    database_config.use_wal_mode = config.getboolean(DATABASE_SECTION, DATABASE_USE_WAL_MODE, fallback=True)
    database_config.busy_timeout_ms = config.getint(DATABASE_SECTION, DATABASE_BUSY_TIMEOUT_MS, fallback=30000)
    database_config.db_max_retries = config.getint(DATABASE_SECTION, DATABASE_DB_MAX_RETRIES, fallback=5)
    database_config.db_retry_delay = config.getfloat(DATABASE_SECTION, DATABASE_DB_RETRY_DELAY, fallback=0.3)
    if logger:
        logger.info("  数据库文件路径: %s", database_config.database_path)
        logger.info("  数据库不存在时是否自动创建: %s", database_config.create_if_not_exists)
        logger.info("  是否启用 WAL 模式: %s", database_config.use_wal_mode)
        logger.info("  数据库锁定等待超时（毫秒）: %s", database_config.busy_timeout_ms)
        logger.info("  遇到 database is locked / busy 时的重试次数: %s", database_config.db_max_retries)
        logger.info("  遇到 database is locked / busy 时的重试间隔（秒）: %s", database_config.db_retry_delay)
    return database_config
