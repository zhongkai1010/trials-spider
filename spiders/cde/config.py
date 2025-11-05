"""CDE 配置加载模块

提供配置文件的加载、读取、验证等功能。
职责分离：获取配置和验证配置分开处理。
"""

import logging
from pathlib import Path
from typing import Any, Dict, Tuple

from common.ini import load_ini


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


def get_scraper_config(config, config_dir: Path) -> Dict:
    """
    获取抓取器配置

    Args:
        config: ConfigParser 对象
        config_dir: 配置文件所在目录

    Returns:
        Dict: 抓取器配置字典
    """
    # 处理保存目录路径
    save_dir_str = config.get("scraper", "save_dir", default="")
    if not save_dir_str:
        # 如果 save_dir 为空，尝试使用 parser_dir
        save_dir_str = config.get("parser", "parser_dir", default="")
    if not save_dir_str:
        # 如果还是为空，使用默认路径
        save_dir_str = "spiders/cde/data/html"
    default_save_dir = config_dir / "data" / "html"
    save_dir = _resolve_path(save_dir_str, config_dir, default_save_dir)

    # 处理权限列表
    permissions_str = config.get("scraper", "permissions", default="geolocation")
    permissions = [p.strip() for p in permissions_str.split(",") if p.strip()]

    user_agent = config.get("scraper", "user_agent", default="")

    return {
        "enabled": config.getboolean("scraper", "enabled", default=True),
        "start_page": config.getint("scraper", "start_page", default=1),
        "end_page": config.getint("scraper", "end_page", default=100),
        "max_workers": config.getint("scraper", "max_workers", default=5),
        "target_url": config.get("scraper", "target_url", default=""),
        "save_dir": save_dir,
        "request_delay": config.getint("scraper", "request_delay", default=500),
        "page_timeout": config.getint("scraper", "page_timeout", default=30),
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


def get_parser_config(config, config_dir: Path) -> Dict:
    """
    获取解析配置

    Args:
        config: ConfigParser 对象
        config_dir: 配置文件所在目录

    Returns:
        Dict: 解析配置字典
    """
    # 处理解析目录路径
    parser_dir_str = config.get("parser", "parser_dir", default="")
    default_parser_dir = config_dir / "data" / "html"
    parser_dir = _resolve_path(parser_dir_str, config_dir, default_parser_dir)

    # 处理输出目录路径
    output_dir_str = config.get("parser", "output_dir", default="")
    default_output_dir = config_dir / "data" / "json"
    output_dir = _resolve_path(output_dir_str, config_dir, default_output_dir)

    # 处理保存目录路径（可选）
    save_dir_str = config.get("parser", "save_dir", default="")
    save_dir = None
    if save_dir_str:
        default_save_dir = config_dir / "data" / "html_backup"
        save_dir = _resolve_path(save_dir_str, config_dir, default_save_dir)

    return {
        "enabled": config.getboolean("parser", "enabled", default=True),
        "max_workers": config.getint("parser", "max_workers", default=1),
        "parser_dir": parser_dir,
        "save_dir": save_dir,
        "output_dir": output_dir,
        "delete_source_file": config.getboolean(
            "parser", "delete_source_file", default=False
        ),
    }


def get_log_config(config, config_dir: Path) -> Dict:
    """
    获取日志配置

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


def get_store_config(config, config_dir: Path) -> Dict:
    """
    获取存储配置

    Args:
        config: ConfigParser 对象
        config_dir: 配置文件所在目录

    Returns:
        Dict: 存储配置字典
    """
    # 处理数据目录路径
    data_dir_str = config.get("store", "data_dir", default="")
    default_data_dir = config_dir / "data" / "json"
    data_dir = _resolve_path(data_dir_str, config_dir, default_data_dir)

    # 处理数据库路径
    database_path_str = config.get("store", "database_path", default="")
    default_database_path = config_dir / "data" / "database.db"
    database_path = _resolve_path(database_path_str, config_dir, default_database_path)

    return {
        "enabled": config.getboolean("store", "enabled", default=True),
        "max_workers": config.getint("store", "max_workers", default=1),
        "data_dir": data_dir,
        "database_path": database_path,
        "create_if_not_exists": config.getboolean(
            "store", "create_if_not_exists", default=True
        ),
        "timeout": config.getint("store", "timeout", default=20),
        "use_wal_mode": config.getboolean("store", "use_wal_mode", default=True),
        "delete_source_file": config.getboolean(
            "store", "delete_source_file", default=False
        ),
    }


def build_full_config(config, config_path: Path) -> Dict:
    """
    构建完整的配置字典

    Args:
        config: ConfigParser 对象
        config_path: 配置文件路径

    Returns:
        Dict: 完整的配置字典
    """
    config_dir = config_path.parent

    log_config = get_log_config(config, config_dir)
    scraper_config = get_scraper_config(config, config_dir)
    parser_config = get_parser_config(config, config_dir)
    store_config = get_store_config(config, config_dir)

    return {
        "log": log_config,
        "scraper": scraper_config,
        "parser": parser_config,
        "store": store_config,
    }


def validate_scraper_config(scraper_config: Dict) -> Tuple[bool, str]:
    """
    验证抓取任务配置

    Args:
        scraper_config: 抓取器配置字典

    Returns:
        Tuple[bool, str]: (是否有效, 错误信息)
    """
    scraper_enabled = scraper_config.get("enabled", True)

    # 如果未启用，跳过验证
    if not scraper_enabled:
        return True, ""

    start_page = scraper_config.get("start_page", 0)
    end_page = scraper_config.get("end_page", 0)
    max_workers = scraper_config.get("max_workers", 0)
    save_dir = scraper_config.get("save_dir")

    # 验证 start_page 必须大于 0
    if start_page <= 0:
        return False, "抓取任务启用时，起始页数必须大于0！"

    # 验证 end_page 必须大于 start_page
    if end_page <= start_page:
        return False, "抓取任务启用时，结束页数必须大于起始页数！"

    # 验证 max_workers 必须大于 0
    if max_workers <= 0:
        return False, "抓取任务启用时，线程处理最多个数必须大于0！"

    # 验证 end_page - start_page 必须大于等于 max_workers
    page_range = end_page - start_page
    if page_range < max_workers:
        return (
            False,
            f"抓取任务启用时，页面范围（结束页数-起始页数={page_range}）必须大于等于线程处理最多个数（{max_workers}）！",
        )

    # 验证 save_dir 不能为空（现在是 Path 对象）
    if not save_dir:
        return False, "抓取任务启用时，保存目录不能为空！"

    return True, ""


def validate_parser_config(parser_config: Dict) -> Tuple[bool, str]:
    """
    验证解析任务配置

    Args:
        parser_config: 解析配置字典

    Returns:
        Tuple[bool, str]: (是否有效, 错误信息)
    """
    parser_enabled = parser_config.get("enabled", True)

    # 如果未启用，跳过验证
    if not parser_enabled:
        return True, ""

    parser_dir = parser_config.get("parser_dir")
    output_dir = parser_config.get("output_dir")

    # 验证 parser_dir 不能为空（现在是 Path 对象）
    if not parser_dir:
        return False, "解析任务启用时，解析目录不能为空！"

    # 验证 output_dir 不能为空（现在是 Path 对象）
    if not output_dir:
        return False, "解析任务启用时，输出目录不能为空！"

    # save_dir 是可选的，不需要验证

    return True, ""


def validate_store_config(store_config: Dict) -> Tuple[bool, str]:
    """
    验证存储任务配置

    Args:
        store_config: 存储配置字典

    Returns:
        Tuple[bool, str]: (是否有效, 错误信息)
    """
    store_enabled = store_config.get("enabled", True)

    # 如果未启用，跳过验证
    if not store_enabled:
        return True, ""

    # 验证 data_dir 不能为空（现在是 Path 对象）
    data_dir = store_config.get("data_dir")
    if not data_dir:
        return False, "存储任务启用时，数据目录不能为空！"

    # 验证 database_path 不能为空（现在是 Path 对象）
    database_path = store_config.get("database_path")
    if not database_path:
        return False, "存储任务启用时，数据库路径不能为空！"

    return True, ""


def validate_config(full_config: Dict) -> Tuple[bool, str]:
    """
    验证配置

    根据各个节点的 enabled 标志进行相应的验证：
    - scraper.enabled: 验证抓取任务配置
    - parser.enabled: 验证解析任务配置
    - store.enabled: 验证存储任务配置

    Args:
        full_config: 完整配置字典

    Returns:
        Tuple[bool, str]: (是否有效, 错误信息)
    """
    # 验证 scraper 配置
    scraper_config = full_config.get("scraper", {})
    is_valid, error_msg = validate_scraper_config(scraper_config)
    if not is_valid:
        return False, error_msg

    # 验证 parser 配置
    parser_config = full_config.get("parser", {})
    is_valid, error_msg = validate_parser_config(parser_config)
    if not is_valid:
        return False, error_msg

    # 验证 store 配置
    store_config = full_config.get("store", {})
    is_valid, error_msg = validate_store_config(store_config)
    if not is_valid:
        return False, error_msg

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
        full_config = build_full_config(config_or_error, config_path)
    except Exception as e:
        return False, {}, f"构建配置失败: {e}"

    # 3. 验证配置
    is_valid, error_msg = validate_config(full_config)
    if not is_valid:
        return False, {}, error_msg

    return True, full_config, ""
