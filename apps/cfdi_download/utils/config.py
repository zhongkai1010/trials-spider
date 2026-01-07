"""
配置读取模块（CFDI 下载版）

提供配置文件读取和解析功能，供 apps/cfdi_download 使用。
"""

import configparser
from pathlib import Path
from typing import Any, Dict, Optional

# 统一默认配置，便于集中管理
DEFAULT_API_CONFIG: Dict[str, Any] = {
    "base_url": "https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do",
    "retry_count": 3,
    "request_delay": 1.0,
}

DEFAULT_DOWNLOAD_CONFIG: Dict[str, Any] = {
    "max_workers": 10,
    "download_path": Path(""),
    "database_path": Path(""),
    "use_wal_mode": True,
    "db_batch_enabled": True,
    "page_size": 10,
    "timeout": 30,
}


def load_config(
    config_path: Path, encoding: str = "utf-8"
) -> configparser.ConfigParser:
    """
    读取 INI 配置文件并返回 ConfigParser 对象。

    Args:
        config_path: 配置文件路径（Path 对象）
        encoding: 文件编码，默认 utf-8

    Returns:
        configparser.ConfigParser: 已加载配置的对象

    Raises:
        FileNotFoundError: 当配置文件不存在时抛出
    """
    config = configparser.ConfigParser(interpolation=None)

    if not config_path.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    config.read(config_path, encoding=encoding)
    return config


def build_config(
    config: configparser.ConfigParser, config_path: Optional[Path] = None
) -> Dict[str, Any]:
    """
    从配置文件中提取下载任务相关配置。

    Args:
        config: ConfigParser 对象
        config_path: 配置文件路径（可选），用于解析相对路径

    Returns:
        dict: 下载任务配置字典
    """
    download_config: Dict[str, Any] = {}

    # 从 [api] 部分读取 API 配置
    if config.has_section("api"):
        download_config["base_url"] = config.get(
            "api", "base_url", fallback=DEFAULT_API_CONFIG["base_url"]
        )
        download_config["retry_count"] = config.getint(
            "api", "retry_count", fallback=DEFAULT_API_CONFIG["retry_count"]
        )
        download_config["request_delay"] = config.getfloat(
            "api", "request_delay", fallback=DEFAULT_API_CONFIG["request_delay"]
        )
    else:
        download_config.update(DEFAULT_API_CONFIG)

    # 从 [download] 部分读取下载配置
    if config.has_section("download"):
        download_config["max_workers"] = config.getint(
            "download", "max_workers", fallback=10
        )

        # 处理 download_path（相对路径转换为绝对路径）
        download_path_str = config.get("download", "download_path", fallback="").strip()
        if download_path_str:
            if config_path:
                config_dir = config_path.parent
            else:
                config_dir = Path.cwd()
            download_path = (config_dir / download_path_str).resolve()
        else:
            download_path = Path("")
        download_config["download_path"] = download_path

        download_config["db_batch_enabled"] = config.getboolean(
            "download", "db_batch_enabled", fallback=True
        )
        download_config["page_size"] = config.getint(
            "download", "page_size", fallback=10
        )
        download_config["timeout"] = config.getfloat(
            "download", "timeout", fallback=30.0
        )
    else:
        download_config.update(DEFAULT_DOWNLOAD_CONFIG)

    # 从 [database] 部分读取数据库配置
    if config.has_section("database"):
        # 处理 database_path（相对路径转换为绝对路径）
        database_path_str = config.get("database", "database_path", fallback="").strip()
        if database_path_str:
            if config_path:
                config_dir = config_path.parent
            else:
                config_dir = Path.cwd()
            database_path = (config_dir / database_path_str).resolve()
        else:
            database_path = Path("")
        download_config["database_path"] = database_path

        download_config["use_wal_mode"] = config.getboolean(
            "database", "use_wal_mode", fallback=True
        )
    else:
        download_config["database_path"] = Path("")
        download_config["use_wal_mode"] = True

    _validate_download_config(download_config)

    return download_config


def _validate_download_config(download_config: Dict[str, Any]) -> None:
    """校验配置字段的取值范围，确保关键参数合理。"""
    max_workers = int(download_config.get("max_workers", 0))
    page_size = int(download_config.get("page_size", 0))
    timeout = float(download_config.get("timeout", 0))
    retry_count = int(download_config.get("retry_count", 0))

    if max_workers < 1:
        raise ValueError("max_workers 必须大于等于 1")
    if page_size < 1:
        raise ValueError("page_size 必须大于等于 1")
    if timeout <= 0:
        raise ValueError("timeout 必须为正数（秒）")
    if retry_count < 0:
        raise ValueError("retry_count 必须大于等于 0")
