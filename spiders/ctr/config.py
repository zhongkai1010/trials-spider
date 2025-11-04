"""CHICTR 配置加载模块

提供配置文件的加载、读取、验证等功能。
职责分离：获取配置和验证配置分开处理。
"""

import logging
from pathlib import Path
from typing import Any, Dict, Tuple

from common.ini import load_ini


def load_config_file(config_path: Path) -> Tuple[bool, Any]:
    """
    加载配置文件

    Args:
        config_path: 配置文件路径

    Returns:
        Tuple[bool, Any]: (是否成功, ConfigParser对象或错误信息)
    """
    try:
        config = load_ini(config_path)
        return True, config
    except Exception as e:
        return False, str(e)


def get_log_config(config) -> Dict:
    """
    获取日志配置

    Args:
        config: ConfigParser 对象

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

    return {
        "enabled": config.getboolean("log", "enabled", default=True),
        "level": level,
        "log_dir": config.get("log", "log_dir", default=""),
        "log_filename": config.get("log", "log_filename", default="scraper.log"),
        "console": config.getboolean("log", "console", default=True),
        "file": config.getboolean("log", "file", default=True),
        "encoding": config.get("log", "encoding", default="utf-8"),
    }


def get_scraper_config(config) -> Dict:
    """
    获取抓取器配置

    Args:
        config: ConfigParser 对象

    Returns:
        Dict: 抓取器配置字典
    """
    # 处理权限列表
    permissions_str = config.get("scraper", "permissions", default="geolocation")
    permissions = [p.strip() for p in permissions_str.split(",") if p.strip()]

    user_agent = config.get("scraper", "user_agent", default="")

    return {
        "enabled": config.getboolean("scraper", "enabled", default=True),
        "start_page": config.getint("scraper", "start_page", default=1),
        "end_page": config.getint("scraper", "end_page", default=10),
        "max_workers": config.getint("scraper", "max_workers", default=5),
        "database_path": config.get("scraper", "database_path", default=""),
        "base_url": config.get(
            "scraper", "base_url", default="https://www.chictr.org.cn/searchproj.html"
        ),
        "create_if_not_exists": config.getboolean(
            "scraper", "create_if_not_exists", default=True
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


def get_download_config(config) -> Dict:
    """
    获取下载器配置

    Args:
        config: ConfigParser 对象

    Returns:
        Dict: 下载器配置字典
    """
    # 处理权限列表
    permissions_str = config.get("download", "permissions", default="geolocation")
    permissions = [p.strip() for p in permissions_str.split(",") if p.strip()]

    user_agent = config.get("download", "user_agent", default="")

    download_path = config.get("download", "download_path", default="")
    save_path = config.get("download", "save_path", default="")
    # 如果 save_path 为空，使用 download_path
    if not save_path:
        save_path = download_path

    return {
        "enabled": config.getboolean("download", "enabled", default=True),
        "base_url": config.get(
            "download", "base_url", default="https://www.chictr.org.cn/showproj.html"
        ),
        "max_workers": config.getint("download", "max_workers", default=5),
        "download_path": download_path,
        "save_path": save_path,
        "database_path": config.get("download", "database_path", default=""),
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


def build_full_config(config) -> Dict:
    """
    构建完整的配置字典

    Args:
        config: ConfigParser 对象

    Returns:
        Dict: 完整的配置字典
    """
    log_config = get_log_config(config)
    scraper_config = get_scraper_config(config)
    download_config = get_download_config(config)

    return {
        "log": log_config,
        "scraper": scraper_config,
        "download": download_config,
    }


def validate_scraper_config(scraper_config: Dict) -> Tuple[bool, str]:
    """
    验证抓取器配置

    Args:
        scraper_config: 抓取器配置字典

    Returns:
        Tuple[bool, str]: (是否有效, 错误信息)
    """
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
    """
    验证下载器配置

    Args:
        download_config: 下载器配置字典

    Returns:
        Tuple[bool, str]: (是否有效, 错误信息)
    """
    max_workers = download_config.get("max_workers", 5)

    if max_workers <= 0 or max_workers > 100:
        return False, f"线程数量({max_workers})必须在1-100之间"

    return True, ""


def load_and_validate_config(config_path: Path) -> Tuple[bool, Dict, str]:
    """
    加载并验证配置文件

    Args:
        config_path: 配置文件路径

    Returns:
        Tuple[bool, Dict, str]: (是否成功, 配置字典, 错误信息)
    """
    # 加载配置文件
    success, config_or_error = load_config_file(config_path)
    if not success:
        return False, {}, f"加载配置文件失败: {config_or_error}"

    # 构建完整配置
    full_config = build_full_config(config_or_error)

    # 验证抓取器配置
    scraper_config = full_config.get("scraper", {})
    if scraper_config.get("enabled", True):
        valid, error_msg = validate_scraper_config(scraper_config)
        if not valid:
            return False, {}, f"配置验证失败: {error_msg}"

    # 验证下载器配置
    download_config = full_config.get("download", {})
    if download_config.get("enabled", True):
        valid, error_msg = validate_download_config(download_config)
        if not valid:
            return False, {}, f"下载配置验证失败: {error_msg}"

    return True, full_config, ""
