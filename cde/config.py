"""CDE 配置加载模块

提供配置文件的加载、读取、验证等功能。
职责分离：获取配置和验证配置分开处理。
"""

from pathlib import Path
from typing import Any, Dict, Tuple

from tools.ini import load_ini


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


def get_scraper_config(config) -> Dict:
    """
    获取抓取器配置

    Args:
        config: ConfigParser 对象

    Returns:
        Dict: 抓取器配置字典
    """
    save_dir = config.get("scraper", "save_dir", default="")
    if not save_dir:
        save_dir = config.get("output", "output_dir", default="cde/files")

    return {
        "start_page": config.getint("scraper", "start_page", default=1),
        "end_page": config.getint("scraper", "end_page", default=100),
        "thread_count": config.getint("scraper", "thread_count", default=5),
        "target_url": config.get("scraper", "target_url", default=""),
        "save_dir": save_dir,
        "request_delay": config.getint("scraper", "request_delay", default=500),
        "page_timeout": config.getint("scraper", "page_timeout", default=30),
        "headless": config.getboolean("scraper", "headless", default=True),
        "slow_mo": config.getint("scraper", "slow_mo", default=500),
    }


def get_browser_config(config) -> Dict:
    """
    获取浏览器配置

    Args:
        config: ConfigParser 对象

    Returns:
        Dict: 浏览器配置字典
    """
    permissions_str = config.get("browser", "permissions", default="geolocation")
    permissions = [p.strip() for p in permissions_str.split(",") if p.strip()]

    user_agent = config.get("browser", "user_agent", default="")

    return {
        "viewport_width": config.getint("browser", "viewport_width", default=1920),
        "viewport_height": config.getint("browser", "viewport_height", default=1080),
        "user_agent": user_agent if user_agent else None,
        "locale": config.get("browser", "locale", default="zh-CN"),
        "timezone": config.get("browser", "timezone", default="Asia/Shanghai"),
        "permissions": permissions,
    }


def get_redis_config(config) -> Dict:
    """
    获取 Redis 配置

    Args:
        config: ConfigParser 对象

    Returns:
        Dict: Redis 配置字典
    """
    return {
        "host": config.get("redis", "host", default="localhost"),
        "port": config.getint("redis", "port", default=6379),
        "db": config.getint("redis", "db", default=0),
        "password": config.get("redis", "password", default=""),
        "decode_responses": config.getboolean(
            "redis", "decode_responses", default=True
        ),
        "max_connections": config.getint("redis", "max_connections", default=50),
        "socket_timeout": config.getint("redis", "socket_timeout", default=5),
        "socket_connect_timeout": config.getint(
            "redis", "socket_connect_timeout", default=5
        ),
        "retry_on_timeout": config.getboolean(
            "redis", "retry_on_timeout", default=True
        ),
        "health_check_interval": config.getint(
            "redis", "health_check_interval", default=30
        ),
    }


def get_sqlite_config(config) -> Dict:
    """
    获取 SQLite 配置

    Args:
        config: ConfigParser 对象

    Returns:
        Dict: SQLite 配置字典
    """
    return {
        "database_path": config.get(
            "sqlite", "database_path", default="cde/data/database.db"
        ),
        "create_if_not_exists": config.getboolean(
            "sqlite", "create_if_not_exists", default=True
        ),
        "timeout": config.getint("sqlite", "timeout", default=20),
        "use_wal_mode": config.getboolean("sqlite", "use_wal_mode", default=True),
    }


def get_output_config(config) -> Dict:
    """
    获取输出配置

    Args:
        config: ConfigParser 对象

    Returns:
        Dict: 输出配置字典
    """
    return {
        "output_dir": config.get("output", "output_dir", default="cde/files"),
        "file_name_format": config.get(
            "output",
            "file_name_format",
            default="page_{page_number}_{timestamp}.html",
        ),
        "save_raw_html": config.getboolean("output", "save_raw_html", default=True),
        "save_parsed_data": config.getboolean(
            "output", "save_parsed_data", default=True
        ),
        "parsed_data_format": config.get(
            "output", "parsed_data_format", default="json"
        ),
    }


def build_full_config(config) -> Dict:
    """
    构建完整的配置字典

    Args:
        config: ConfigParser 对象

    Returns:
        Dict: 完整的配置字典
    """
    scraper_config = get_scraper_config(config)
    browser_config = get_browser_config(config)
    redis_config = get_redis_config(config)
    sqlite_config = get_sqlite_config(config)
    output_config = get_output_config(config)

    return {
        **scraper_config,
        **browser_config,
        "redis": redis_config,
        "sqlite": sqlite_config,
        "output": output_config,
    }


def validate_config(config_dict: Dict) -> Tuple[bool, str]:
    """
    验证配置

    Args:
        config_dict: 配置字典

    Returns:
        Tuple[bool, str]: (是否有效, 错误信息)
    """
    start_page = config_dict.get("start_page", 0)
    end_page = config_dict.get("end_page", 0)
    thread_count = config_dict.get("thread_count", 0)

    # 验证起始页数和结束页数
    if start_page <= 0 or end_page <= 0:
        return False, "起始页数和结束页数必须大于0！"

    # 验证起始页数不能大于结束页数
    if start_page > end_page:
        return False, "起始页数不能大于结束页数！"

    # 验证线程数量
    if not (1 <= thread_count <= 100):
        return False, "线程数量必须为1-100之间的数字！"

    return True, ""


def load_and_validate_config(config_path: Path) -> Tuple[bool, Dict, str]:
    """
    加载并验证配置（便捷函数）

    Args:
        config_path: 配置文件路径

    Returns:
        Tuple[bool, Dict, str]: (是否成功, 配置字典或None, 错误信息)
    """
    # 1. 加载配置文件
    success, config_or_error = load_config_file(config_path)
    if not success:
        return False, {}, config_or_error

    # 2. 构建配置字典
    try:
        config_dict = build_full_config(config_or_error)
    except Exception as e:
        return False, {}, f"构建配置失败: {e}"

    # 3. 验证配置
    is_valid, error_msg = validate_config(config_dict)
    if not is_valid:
        return False, {}, error_msg

    return True, config_dict, ""

