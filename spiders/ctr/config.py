"""CHICTR 配置加载模块

提供配置文件的加载、读取、验证等功能。
职责分离：获取配置和验证配置分开处理。
"""

import logging
from pathlib import Path
from typing import Dict, Tuple


def _resolve_path(path_str: str, config_dir: Path, default_path: Path) -> Path:
    """解析路径配置

    Args:
        path_str: 路径字符串（可以是空字符串、相对路径或绝对路径）
        config_dir: 配置文件所在目录（作为相对路径的基准）
        default_path: 默认路径（当 path_str 为空时使用）

    Returns:
        Path: 解析后的绝对路径
    """
    if not path_str or not path_str.strip():
        return default_path.resolve()

    path_str = path_str.strip()
    path_obj = Path(path_str)

    # 如果是绝对路径，直接使用
    if path_obj.is_absolute():
        return path_obj.resolve()

    # 如果是相对路径，相对于配置文件目录
    return (config_dir / path_str).resolve()


def get_log_config(config, config_dir: Path) -> Dict:
    """获取日志配置

    Args:
        config: ConfigParser 对象
        config_dir: 配置文件所在目录

    Returns:
        Dict: 日志配置字典
    """
    # 日志级别字符串到 logging 级别的映射
    level_map = {
        "DEBUG": logging.DEBUG,
        "INFO": logging.INFO,
        "WARNING": logging.WARNING,
        "ERROR": logging.ERROR,
        "CRITICAL": logging.CRITICAL,
    }

    level_str = config.get("log", "level", default="INFO").upper()
    level = level_map.get(level_str, logging.INFO)

    # 处理日志目录路径
    log_dir_str = config.get("log", "log_dir", default="")
    default_log_dir = config_dir / "logs"
    log_dir = _resolve_path(log_dir_str, config_dir, default_log_dir)

    return {
        "enabled": config.getboolean("log", "enabled", default=True),
        "level": level,
        "log_dir": log_dir,
        "log_filename": config.get("log", "log_filename", default="scraper.log"),
        "console": config.getboolean("log", "console", default=True),
        "file": config.getboolean("log", "file", default=True),
        "encoding": config.get("log", "encoding", default="utf-8"),
    }


def get_scraper_config(config, config_dir: Path) -> Dict:
    """获取抓取器配置

    Args:
        config: ConfigParser 对象
        config_dir: 配置文件所在目录

    Returns:
        Dict: 抓取器配置字典
    """
    # 处理权限列表
    permissions_str = config.get("scraper", "permissions", default="geolocation")
    permissions = [p.strip() for p in permissions_str.split(",") if p.strip()]

    user_agent = config.get("scraper", "user_agent", default="")

    # 处理数据库路径
    database_path_str = config.get("scraper", "database_path", default="")
    default_database_path = config_dir / "database.db"
    database_path = _resolve_path(database_path_str, config_dir, default_database_path)

    return {
        "enabled": config.getboolean("scraper", "enabled", default=True),
        "start_page": config.getint("scraper", "start_page", default=1),
        "end_page": config.getint("scraper", "end_page", default=10),
        "max_workers": config.getint("scraper", "max_workers", default=5),
        "database_path": database_path,
        "base_url": config.get(
            "scraper", "base_url", default="https://www.chictr.org.cn/searchproj.html"
        ),
        "use_wal_mode": config.getboolean("scraper", "use_wal_mode", default=True),
        "headless": config.getboolean("scraper", "headless", default=True),
        "slow_mo": config.getint("scraper", "slow_mo", default=500),
        # 浏览器配置
        "viewport_width": config.getint("scraper", "viewport_width", default=1920),
        "viewport_height": config.getint("scraper", "viewport_height", default=1080),
        "user_agent": user_agent if user_agent else None,
        "locale": config.get("scraper", "locale", default="zh-CN"),
        "timezone": config.get("scraper", "timezone", default="Asia/Shanghai"),
        "permissions": permissions,
    }


def get_download_config(config, config_dir: Path) -> Dict:
    """获取下载器配置

    Args:
        config: ConfigParser 对象
        config_dir: 配置文件所在目录

    Returns:
        Dict: 下载器配置字典
    """
    # 处理权限列表
    permissions_str = config.get("download", "permissions", default="geolocation")
    permissions = [p.strip() for p in permissions_str.split(",") if p.strip()]

    user_agent = config.get("download", "user_agent", default="")

    # 处理下载路径
    download_path_str = config.get("download", "download_path", default="")
    default_download_path = config_dir / "download"
    download_path = _resolve_path(download_path_str, config_dir, default_download_path)

    # 处理数据库路径
    database_path_str = config.get("download", "database_path", default="")
    default_database_path = config_dir / "database.db"
    database_path = _resolve_path(database_path_str, config_dir, default_database_path)

    return {
        "enabled": config.getboolean("download", "enabled", default=True),
        "base_url": config.get(
            "download", "base_url", default="https://www.chictr.org.cn/showproj.html"
        ),
        "max_workers": config.getint("download", "max_workers", default=5),
        "download_path": download_path,
        "database_path": database_path,
        "headless": config.getboolean("download", "headless", default=True),
        "slow_mo": config.getint("download", "slow_mo", default=500),
        # 浏览器配置
        "viewport_width": config.getint("download", "viewport_width", default=1920),
        "viewport_height": config.getint("download", "viewport_height", default=1080),
        "user_agent": user_agent if user_agent else None,
        "locale": config.get("download", "locale", default="zh-CN"),
        "timezone": config.get("download", "timezone", default="Asia/Shanghai"),
        "permissions": permissions,
    }


def get_parser_config(config, config_dir: Path) -> Dict:
    """获取解析器配置

    Args:
        config: ConfigParser 对象
        config_dir: 配置文件所在目录

    Returns:
        Dict: 解析器配置字典
    """
    # 处理解析目录路径
    parser_dir_str = config.get("parser", "parser_dir", default="")
    default_parser_dir = config_dir / "data" / "html"
    parser_dir = _resolve_path(parser_dir_str, config_dir, default_parser_dir)

    # 处理数据库路径
    database_path_str = config.get("parser", "database_path", default="")
    default_database_path = config_dir / "data" / "database.db"
    database_path = _resolve_path(database_path_str, config_dir, default_database_path)

    # 处理保存路径（可选，如果为空则返回 None）
    save_path_str = config.get("parser", "save_path", default="")
    save_path = None
    if save_path_str and save_path_str.strip():
        save_path_str_stripped = save_path_str.strip()
        save_path_obj = Path(save_path_str_stripped)
        # 如果已经是绝对路径，直接使用；否则相对于配置目录解析
        if save_path_obj.is_absolute():
            save_path = save_path_obj.resolve()
        else:
            save_path = (config_dir / save_path_str_stripped).resolve()

    return {
        "enabled": config.getboolean("parser", "enabled", default=True),
        "parser_dir": parser_dir,
        "database_path": database_path,
        "create_if_not_exists": config.getboolean(
            "parser", "create_if_not_exists", default=True
        ),
        "use_wal_mode": config.getboolean("parser", "use_wal_mode", default=True),
        "max_workers": config.getint("parser", "max_workers", default=5),
        "delete_source_file": config.getboolean(
            "parser", "delete_source_file", default=False
        ),
        "save_path": save_path,
    }


def build_full_config(config, config_path: Path) -> Dict:
    """构建完整的配置字典

    Args:
        config: ConfigParser 对象
        config_path: 配置文件路径

    Returns:
        Dict: 完整的配置字典
    """
    config_dir = config_path.parent

    log_config = get_log_config(config, config_dir)
    scraper_config = get_scraper_config(config, config_dir)
    download_config = get_download_config(config, config_dir)
    parser_config = get_parser_config(config, config_dir)

    return {
        "log": log_config,
        "scraper": scraper_config,
        "download": download_config,
        "parser": parser_config,
    }


def validate_scraper_config(scraper_config: Dict) -> Tuple[bool, str]:
    """验证抓取器配置

    Args:
        scraper_config: 抓取器配置字典

    Returns:
        Tuple[bool, str]: (是否有效, 错误信息)
    """
    # 如果未启用，跳过验证
    if not scraper_config.get("enabled", True):
        return True, ""

    start_page = scraper_config.get("start_page", 1)
    end_page = scraper_config.get("end_page", 10)
    max_workers = scraper_config.get("max_workers", 5)

    if start_page <= 0:
        return False, "开始页数必须大于0"

    if end_page < start_page:
        return False, f"结束页数({end_page})不能小于开始页数({start_page})"

    if max_workers <= 0 or max_workers > 100:
        return False, f"线程数量({max_workers})必须在1-100之间"

    return True, ""


def validate_download_config(download_config: Dict) -> Tuple[bool, str]:
    """验证下载器配置

    Args:
        download_config: 下载器配置字典

    Returns:
        Tuple[bool, str]: (是否有效, 错误信息)
    """
    # 如果未启用，跳过验证
    if not download_config.get("enabled", True):
        return True, ""

    max_workers = download_config.get("max_workers", 5)

    if max_workers <= 0 or max_workers > 100:
        return False, f"线程数量({max_workers})必须在1-100之间"

    return True, ""


def validate_parser_config(parser_config: Dict) -> Tuple[bool, str]:
    """验证解析器配置

    Args:
        parser_config: 解析器配置字典

    Returns:
        Tuple[bool, str]: (是否有效, 错误信息)
    """
    # 如果未启用，跳过验证
    if not parser_config.get("enabled", True):
        return True, ""

    parser_dir = parser_config.get("parser_dir")
    database_path = parser_config.get("database_path")
    max_workers = parser_config.get("max_workers", 5)

    if not parser_dir:
        return False, "解析目录不能为空"

    if not database_path:
        return False, "数据库路径不能为空"

    if max_workers <= 0 or max_workers > 100:
        return False, f"线程数量({max_workers})必须在1-100之间"

    return True, ""
