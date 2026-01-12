"""
配置加载模块（SOP 站点名称映射版）

提供配置文件读取和解析功能。
"""

import configparser
from pathlib import Path
from typing import Dict, Any

DEFAULT_DATABASE_CONFIG = {
    "database_path": "",
    "use_wal_mode": True,
}

DEFAULT_PROCESS_CONFIG = {
    "max_workers": 4,
}


def load_config(config_path: Path) -> configparser.ConfigParser:
    """加载配置文件

    Args:
        config_path: 配置文件路径

    Returns:
        configparser.ConfigParser: 配置解析器对象

    Raises:
        FileNotFoundError: 如果配置文件不存在
        configparser.Error: 如果配置文件格式错误
    """
    if not config_path.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    config = configparser.ConfigParser(interpolation=None)
    config.read(config_path, encoding="utf-8")
    return config


def build_config(
    config: configparser.ConfigParser, config_path: Path
) -> Dict[str, Any]:
    """构建配置字典

    Args:
        config: 配置解析器对象
        config_path: 配置文件路径（用于解析相对路径）

    Returns:
        Dict[str, Any]: 配置字典
    """
    database_config = DEFAULT_DATABASE_CONFIG.copy()

    # 从 [database] 部分读取数据库配置
    if config.has_section("database"):
        # 处理 database_path（相对路径转换为绝对路径）
        database_path_str = config.get("database", "database_path", fallback="").strip()
        if database_path_str:
            config_dir = config_path.parent
            database_path = (config_dir / database_path_str).resolve()
        else:
            database_path = Path("")
        database_config["database_path"] = database_path

        database_config["use_wal_mode"] = config.getboolean(
            "database", "use_wal_mode", fallback=True
        )
    else:
        database_config["database_path"] = Path("")
        database_config["use_wal_mode"] = True

    # 从 [database] 部分读取进程配置
    process_config = DEFAULT_PROCESS_CONFIG.copy()
    if config.has_section("database"):
        process_config["max_workers"] = config.getint(
            "database", "max_workers", fallback=4
        )

    result = {"database": database_config, "process": process_config}
    return result
