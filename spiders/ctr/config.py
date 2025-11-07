"""CHICTR 配置加载模块

提供配置文件的加载、读取、验证等功能。
职责分离：获取配置和验证配置分开处理。
优化点 #8 - 配置管理分散：统一配置管理类，配置验证集中化。

设计说明：
- 配置解析函数（get_*_config）：负责从 ConfigParser 对象中提取和转换配置数据
- 配置验证函数（validate_*_config）：负责验证配置数据的有效性和完整性
- ConfigManager 类：负责配置的生命周期管理（加载、验证、访问、热更新）

保持函数独立的原因：
1. 职责分离：配置解析/验证逻辑与配置管理逻辑分离，符合单一职责原则
2. 可测试性：独立函数可以单独测试，无需创建类实例
3. 可重用性：函数可以在不同场景下灵活使用（测试、工具脚本等）
4. 代码组织：清晰的层次结构，易于维护

所有配置访问应通过 ConfigManager 进行，函数作为内部实现细节。
"""

import logging
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from common.ini import load_ini
from common.log import setup_logger_from_config


def _resolve_path(path_str: str, config_dir: Path, default_path: Path) -> Path:
    """解析路径配置

    优化点 #19 - 输入验证不足：验证路径安全性，防止路径遍历攻击。

    Args:
        path_str: 路径字符串（可以是空字符串、相对路径或绝对路径）
        config_dir: 配置文件所在目录（作为相对路径的基准）
        default_path: 默认路径（当 path_str 为空时使用）

    Returns:
        Path: 解析后的绝对路径

    Raises:
        ValueError: 如果路径不安全
    """
    if not path_str or not path_str.strip():
        resolved = default_path.resolve()
        # 验证默认路径安全性
        # 默认路径应该始终在配置目录内，所以使用 config_dir 作为基础目录
        from common.file import validate_path_safety

        valid, error = validate_path_safety(resolved, config_dir)
        if not valid:
            raise ValueError(f"默认路径不安全: {error}")
        return resolved

    path_str = path_str.strip()
    path_obj = Path(path_str)

    # 解析路径
    if path_obj.is_absolute():
        resolved = path_obj.resolve()
        # 对于绝对路径，允许在项目根目录内（配置目录的父目录的父目录）
        # 这样可以支持使用项目根目录下的路径，如 data/database.db
        project_root = config_dir.parent.parent
        base_dir_for_validation = project_root if project_root.exists() else config_dir
    else:
        # 如果是相对路径，相对于配置文件目录
        resolved = (config_dir / path_str).resolve()
        base_dir_for_validation = config_dir

    # 验证路径安全性（优化点 #19）
    from common.file import validate_path_safety

    valid, error = validate_path_safety(resolved, base_dir_for_validation)
    if not valid:
        raise ValueError(f"路径不安全: {error}")

    return resolved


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
        # 休眠时间配置（优化点 #2）
        "sleep_base_interval": config.getfloat(
            "scraper", "sleep_base_interval", default=0.5
        ),
        "sleep_max_interval": config.getfloat(
            "scraper", "sleep_max_interval", default=5.0
        ),
        "sleep_backoff_factor": config.getfloat(
            "scraper", "sleep_backoff_factor", default=1.5
        ),
        "sleep_page_load_delay": config.getfloat(
            "scraper", "sleep_page_load_delay", default=1.0
        ),
        "sleep_tab_switch_delay": config.getfloat(
            "scraper", "sleep_tab_switch_delay", default=0.5
        ),
        "sleep_error_retry_delay": config.getfloat(
            "scraper", "sleep_error_retry_delay", default=1.0
        ),
        # 数据库批量操作配置（优化点 #3, #26）
        "db_batch_enabled": config.getboolean(
            "scraper", "db_batch_enabled", default=True
        ),
        "db_batch_size": config.getint("scraper", "db_batch_size", default=100),
        # 超时时间配置（优化点 #1）
        "timeout_listening_table": config.getint(
            "scraper", "timeout_listening_table", default=300
        ),
        "timeout_table_visible": config.getint(
            "scraper", "timeout_table_visible", default=10000
        ),
        "timeout_table_check": config.getint(
            "scraper", "timeout_table_check", default=2000
        ),
        "timeout_cell_text": config.getint(
            "scraper", "timeout_cell_text", default=3000
        ),
        "timeout_element_attribute": config.getint(
            "scraper", "timeout_element_attribute", default=3000
        ),
        "timeout_row_visible": config.getint(
            "scraper", "timeout_row_visible", default=5000
        ),
        "timeout_page_load": config.getint(
            "scraper", "timeout_page_load", default=10000
        ),
        "timeout_page_load_download": config.getint(
            "scraper", "timeout_page_load_download", default=30000
        ),
        # 页面加载等待策略配置（优化点 #4）
        "page_load_strategy": config.get(
            "scraper", "page_load_strategy", default="networkidle"
        ),
        # 重试机制配置（优化点 #13）
        "retry_max_retries": config.getint("scraper", "retry_max_retries", default=3),
        "retry_interval": config.getfloat("scraper", "retry_interval", default=1.0),
        "retry_backoff_factor": config.getfloat(
            "scraper", "retry_backoff_factor", default=1.5
        ),
        "retry_max_interval": config.getfloat(
            "scraper", "retry_max_interval", default=10.0
        ),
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
        # 数据库批量操作配置（优化点 #3, #26）
        "db_batch_enabled": config.getboolean(
            "download", "db_batch_enabled", default=True
        ),
        # 超时时间配置（优化点 #1）
        "timeout_page_load": config.getint(
            "download", "timeout_page_load", default=10000
        ),
        "timeout_page_load_download": config.getint(
            "download", "timeout_page_load_download", default=30000
        ),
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

    注意：此函数已被 ConfigManager 类封装，建议使用 ConfigManager 进行配置管理。
    此函数保留用于向后兼容。

    Args:
        config: ConfigParser 对象
        config_path: 配置文件路径

    Returns:
        Dict: 完整的配置字典
    """
    config_dir = config_path.parent

    # 配置管理已统一到 ConfigManager 类（优化点 #8 - 已实现）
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

    # 优化点 #19 - 输入验证不足：验证 URL 格式和路径安全性
    base_url = scraper_config.get("base_url", "")
    if base_url:
        from common.browser import validate_url

        valid, error = validate_url(base_url)
        if not valid:
            return False, f"基础 URL 格式错误: {error}"

    # 验证数据库路径安全性
    database_path = scraper_config.get("database_path")
    if database_path:
        from common.file import validate_path_safety

        valid, error = validate_path_safety(database_path)
        if not valid:
            return False, f"数据库路径不安全: {error}"

    # 优化点 #21 - 配置验证不够严格：增强配置验证，验证所有关键配置项的范围和有效性

    # 验证超时时间范围（毫秒）
    timeout_configs = {
        "timeout_listening_table": (10, 3600, "监听表格超时时间"),  # 10秒到1小时
        "timeout_table_visible": (1000, 60000, "表格可见超时时间"),  # 1秒到60秒
        "timeout_table_check": (500, 10000, "表格检查超时时间"),  # 0.5秒到10秒
        "timeout_cell_text": (500, 10000, "单元格文本超时时间"),  # 0.5秒到10秒
        "timeout_element_attribute": (500, 10000, "元素属性超时时间"),  # 0.5秒到10秒
        "timeout_row_visible": (1000, 30000, "行可见超时时间"),  # 1秒到30秒
        "timeout_page_load": (5000, 120000, "页面加载超时时间"),  # 5秒到120秒
    }

    for timeout_key, (min_val, max_val, desc) in timeout_configs.items():
        timeout_val = scraper_config.get(timeout_key)
        if timeout_val is not None:
            if timeout_val < min_val:
                return (
                    False,
                    f"{desc}({timeout_key})={timeout_val}毫秒，必须大于等于{min_val}毫秒",
                )
            if timeout_val > max_val:
                return (
                    False,
                    f"{desc}({timeout_key})={timeout_val}毫秒，必须小于等于{max_val}毫秒",
                )

    # 验证休眠时间范围（秒）
    sleep_configs = {
        "sleep_base_interval": (0.1, 10.0, "基础休眠间隔"),
        "sleep_max_interval": (0.5, 60.0, "最大休眠间隔"),
        "sleep_backoff_factor": (1.0, 5.0, "退避因子"),
        "sleep_page_load_delay": (0.1, 10.0, "页面加载延迟"),
        "sleep_tab_switch_delay": (0.1, 5.0, "标签切换延迟"),
        "sleep_error_retry_delay": (0.5, 30.0, "错误重试延迟"),
    }

    for sleep_key, (min_val, max_val, desc) in sleep_configs.items():
        sleep_val = scraper_config.get(sleep_key)
        if sleep_val is not None:
            if sleep_val < min_val:
                return (
                    False,
                    f"{desc}({sleep_key})={sleep_val}秒，必须大于等于{min_val}秒",
                )
            if sleep_val > max_val:
                return (
                    False,
                    f"{desc}({sleep_key})={sleep_val}秒，必须小于等于{max_val}秒",
                )

    # 验证批量操作配置
    db_batch_enabled = scraper_config.get("db_batch_enabled", True)
    if isinstance(db_batch_enabled, bool):
        db_batch_size = scraper_config.get("db_batch_size", 100)
        if db_batch_size is not None:
            if db_batch_size < 1:
                return False, f"批量操作大小(db_batch_size)={db_batch_size}，必须大于0"
            if db_batch_size > 10000:
                return (
                    False,
                    f"批量操作大小(db_batch_size)={db_batch_size}，建议不超过10000以避免内存问题",
                )

    # 验证浏览器配置
    viewport_width = scraper_config.get("viewport_width", 1920)
    if viewport_width < 320 or viewport_width > 7680:
        return (
            False,
            f"视口宽度(viewport_width)={viewport_width}，建议范围：320-7680像素",
        )

    viewport_height = scraper_config.get("viewport_height", 1080)
    if viewport_height < 240 or viewport_height > 4320:
        return (
            False,
            f"视口高度(viewport_height)={viewport_height}，建议范围：240-4320像素",
        )

    slow_mo = scraper_config.get("slow_mo", 500)
    if slow_mo < 0 or slow_mo > 10000:
        return False, f"操作延迟(slow_mo)={slow_mo}毫秒，建议范围：0-10000毫秒"

    # 验证页面加载策略（优化点 #4）
    page_load_strategy = scraper_config.get("page_load_strategy", "networkidle")
    valid_strategies = ["domcontentloaded", "load", "networkidle"]
    if page_load_strategy not in valid_strategies:
        return (
            False,
            f"页面加载策略(page_load_strategy)={page_load_strategy}，必须是以下之一: {', '.join(valid_strategies)}",
        )

    # 验证数据库路径（如果提供）
    database_path = scraper_config.get("database_path")
    if database_path:
        from pathlib import Path

        try:
            db_path = Path(database_path)
            # 检查父目录是否存在或可创建
            parent_dir = db_path.parent
            if not parent_dir.exists():
                try:
                    parent_dir.mkdir(parents=True, exist_ok=True)
                except (OSError, PermissionError) as e:
                    return False, f"数据库路径父目录无法创建: {str(e)}"
        except Exception as e:
            return False, f"数据库路径无效: {str(e)}"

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

    # 优化点 #19 - 输入验证不足：验证 URL 格式和路径安全性
    base_url = download_config.get("base_url", "")
    if base_url:
        from common.browser import validate_url

        valid, error = validate_url(base_url)
        if not valid:
            return False, f"基础 URL 格式错误: {error}"

    # 验证下载路径和数据库路径安全性
    download_path = download_config.get("download_path")
    if download_path:
        from common.file import validate_path_safety

        valid, error = validate_path_safety(download_path)
        if not valid:
            return False, f"下载路径不安全: {error}"

    database_path = download_config.get("database_path")
    if database_path:
        from common.file import validate_path_safety

        valid, error = validate_path_safety(database_path)
        if not valid:
            return False, f"数据库路径不安全: {error}"

    # 优化点 #21 - 配置验证不够严格：增强下载器配置验证

    # 验证超时时间范围（毫秒）
    timeout_page_load = download_config.get("timeout_page_load", 10000)
    if timeout_page_load < 1000 or timeout_page_load > 120000:
        return (
            False,
            f"页面加载超时时间(timeout_page_load)={timeout_page_load}毫秒，建议范围：1000-120000毫秒",
        )

    timeout_page_load_download = download_config.get(
        "timeout_page_load_download", 30000
    )
    if timeout_page_load_download < 5000 or timeout_page_load_download > 300000:
        return (
            False,
            f"下载页面加载超时时间(timeout_page_load_download)={timeout_page_load_download}毫秒，建议范围：5000-300000毫秒",
        )

    # 验证浏览器配置
    viewport_width = download_config.get("viewport_width", 1920)
    if viewport_width < 320 or viewport_width > 7680:
        return (
            False,
            f"视口宽度(viewport_width)={viewport_width}，建议范围：320-7680像素",
        )

    viewport_height = download_config.get("viewport_height", 1080)
    if viewport_height < 240 or viewport_height > 4320:
        return (
            False,
            f"视口高度(viewport_height)={viewport_height}，建议范围：240-4320像素",
        )

    slow_mo = download_config.get("slow_mo", 500)
    if slow_mo < 0 or slow_mo > 10000:
        return False, f"操作延迟(slow_mo)={slow_mo}毫秒，建议范围：0-10000毫秒"

    # 验证下载路径（如果提供）
    download_path = download_config.get("download_path")
    if download_path:
        from pathlib import Path

        try:
            dl_path = Path(download_path)
            # 检查目录是否存在或可创建
            if not dl_path.exists():
                try:
                    dl_path.mkdir(parents=True, exist_ok=True)
                except (OSError, PermissionError) as e:
                    return False, f"下载路径无法创建: {str(e)}"
            elif not dl_path.is_dir():
                return False, f"下载路径不是目录: {download_path}"
        except Exception as e:
            return False, f"下载路径无效: {str(e)}"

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

    # 优化点 #19 - 输入验证不足：验证路径安全性
    if parser_dir:
        from common.file import validate_path_safety

        valid, error = validate_path_safety(parser_dir)
        if not valid:
            return False, f"解析目录路径不安全: {error}"

    if database_path:
        from common.file import validate_path_safety

        valid, error = validate_path_safety(database_path)
        if not valid:
            return False, f"数据库路径不安全: {error}"

    save_path = parser_config.get("save_path")
    if save_path:
        from common.file import validate_path_safety

        valid, error = validate_path_safety(save_path)
        if not valid:
            return False, f"保存路径不安全: {error}"

    # 优化点 #21 - 配置验证不够严格：增强解析器配置验证

    # 验证解析目录是否存在
    if parser_dir:
        from pathlib import Path

        try:
            parser_path = Path(parser_dir)
            if not parser_path.exists():
                return False, f"解析目录不存在: {parser_dir}"
            if not parser_path.is_dir():
                return False, f"解析目录不是目录: {parser_dir}"
        except Exception as e:
            return False, f"解析目录路径无效: {str(e)}"

    # 验证数据库路径（如果提供）
    if database_path:
        from pathlib import Path

        try:
            db_path = Path(database_path)
            # 检查父目录是否存在或可创建
            parent_dir = db_path.parent
            if not parent_dir.exists():
                try:
                    parent_dir.mkdir(parents=True, exist_ok=True)
                except (OSError, PermissionError) as e:
                    return False, f"数据库路径父目录无法创建: {str(e)}"
        except Exception as e:
            return False, f"数据库路径无效: {str(e)}"

    return True, ""


def validate_log_config(log_config: Dict) -> Tuple[bool, str]:
    """验证日志配置

    优化点 #21 - 配置验证不够严格：增强日志配置验证。

    Args:
        log_config: 日志配置字典

    Returns:
        Tuple[bool, str]: (是否有效, 错误信息)
    """
    # 验证日志级别
    valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
    level = log_config.get("level", "INFO")
    if isinstance(level, int):
        # 如果是 logging 级别常量，转换为字符串
        level_map = {
            logging.DEBUG: "DEBUG",
            logging.INFO: "INFO",
            logging.WARNING: "WARNING",
            logging.ERROR: "ERROR",
            logging.CRITICAL: "CRITICAL",
        }
        level = level_map.get(level, "INFO")
    else:
        level = str(level).upper()

    if level not in valid_levels:
        return (
            False,
            f"日志级别(level)={level}，必须是以下之一: {', '.join(valid_levels)}",
        )

    # 验证文件编码
    valid_encodings = ["utf-8", "utf-8-sig", "gbk", "gb2312", "ascii", "latin-1"]
    encoding = log_config.get("encoding", "utf-8")
    if encoding.lower() not in valid_encodings:
        return (
            False,
            f"文件编码(encoding)={encoding}，建议使用: {', '.join(valid_encodings)}",
        )

    # 验证日志目录（如果提供）
    log_dir = log_config.get("log_dir")
    if log_dir:
        from pathlib import Path

        try:
            log_path = Path(log_dir)
            # 检查目录是否存在或可创建
            if not log_path.exists():
                try:
                    log_path.mkdir(parents=True, exist_ok=True)
                except (OSError, PermissionError) as e:
                    return False, f"日志目录无法创建: {str(e)}"
            elif not log_path.is_dir():
                return False, f"日志目录不是目录: {log_dir}"
        except Exception as e:
            return False, f"日志目录路径无效: {str(e)}"

    return True, ""


def setup_all_loggers(full_config: Dict[str, Any]) -> None:
    """初始化所有模块的 logger

    统一初始化 CTR 项目所有模块的日志记录器，包括：
    - 主入口 logger
    - 抓取模块 logger（run, task）
    - 下载模块 logger（run, task）
    - 解析模块 logger（run, task, utils）

    日志输出方式（控制台/文件）由配置文件中的 console 和 file 选项控制。

    Args:
        full_config: 完整配置字典，必须包含 "log" 配置节
    """
    log_config = full_config.get("log", {})
    log_dir = log_config.get("log_dir")

    # 使用配置文件中的 console 和 file 设置（不硬编码）
    # 用户可以通过 config.ini 中的 [log] 节的 console 和 file 选项来控制
    # 默认值：console = True, file = True（在 get_log_config 中设置）

    # 初始化主入口 logger
    setup_logger_from_config(
        config=full_config,
        logger_name="spiders.ctr.run",
        default_log_filename="run.log",
        default_log_dir=log_dir,
    )

    # 初始化抓取模块 logger
    setup_logger_from_config(
        config=full_config,
        logger_name="spiders.ctr.scraper.run",
        default_log_filename="scraper.log",
        default_log_dir=log_dir,
    )

    # 初始化抓取任务模块 logger
    setup_logger_from_config(
        config=full_config,
        logger_name="spiders.ctr.scraper.task",
        default_log_filename="scraper.log",
        default_log_dir=log_dir,
    )

    # 初始化下载模块 logger
    setup_logger_from_config(
        config=full_config,
        logger_name="spiders.ctr.download.run",
        default_log_filename="download.log",
        default_log_dir=log_dir,
    )

    # 初始化下载任务模块 logger
    setup_logger_from_config(
        config=full_config,
        logger_name="spiders.ctr.download.task",
        default_log_filename="download.log",
        default_log_dir=log_dir,
    )

    # 初始化解析模块 logger
    setup_logger_from_config(
        config=full_config,
        logger_name="spiders.ctr.parser.run",
        default_log_filename="parser.log",
        default_log_dir=log_dir,
    )

    # 初始化解析任务模块 logger
    setup_logger_from_config(
        config=full_config,
        logger_name="spiders.ctr.parser.task",
        default_log_filename="parser.log",
        default_log_dir=log_dir,
    )

    # 初始化解析工具模块 logger
    setup_logger_from_config(
        config=full_config,
        logger_name="spiders.ctr.parser.utils",
        default_log_filename="parser.log",
        default_log_dir=log_dir,
    )


class ConfigManager:
    """统一配置管理器

    集中管理配置的加载、验证、访问等功能，解决配置管理分散的问题。
    支持配置验证、配置访问、配置热更新等功能。
    """

    def __init__(self, config_path: Optional[Path] = None):
        """初始化配置管理器

        Args:
            config_path: 配置文件路径，如果为 None 则使用默认路径
        """
        if config_path is None:
            # 默认配置文件路径
            config_path = Path(__file__).parent / "config.ini"

        self._config_path = Path(config_path).resolve()
        self._config: Optional[Any] = None  # ConfigParser 对象
        self._full_config: Optional[Dict[str, Any]] = None
        self._logger = logging.getLogger(__name__)

    def load(self) -> bool:
        """加载配置文件

        Returns:
            bool: 是否加载成功
        """
        try:
            self._config = load_ini(self._config_path)
            self._full_config = build_full_config(self._config, self._config_path)
            self._logger.info(f"配置文件加载成功: {self._config_path}")
            return True
        except Exception as e:
            self._logger.error(f"配置文件加载失败: {e}")
            return False

    def validate(self) -> Tuple[bool, str]:
        """验证所有配置

        优化点 #21 - 配置验证不够严格：增强所有配置的验证，包括日志配置。

        Returns:
            Tuple[bool, str]: (是否有效, 错误信息)
        """
        if self._full_config is None:
            return False, "配置未加载，请先调用 load() 方法"

        errors = []

        # 验证日志配置（优化点 #21）
        log_config = self._full_config.get("log", {})
        valid, error_msg = validate_log_config(log_config)
        if not valid:
            errors.append(f"日志配置错误: {error_msg}")

        # 验证抓取器配置
        scraper_config = self._full_config.get("scraper", {})
        valid, error_msg = validate_scraper_config(scraper_config)
        if not valid:
            errors.append(f"抓取器配置错误: {error_msg}")

        # 验证下载器配置
        download_config = self._full_config.get("download", {})
        valid, error_msg = validate_download_config(download_config)
        if not valid:
            errors.append(f"下载器配置错误: {error_msg}")

        # 验证解析器配置
        parser_config = self._full_config.get("parser", {})
        valid, error_msg = validate_parser_config(parser_config)
        if not valid:
            errors.append(f"解析器配置错误: {error_msg}")

        if errors:
            error_message = "; ".join(errors)
            return False, error_message

        return True, ""

    def reload(self) -> bool:
        """重新加载配置文件（支持配置热更新）

        Returns:
            bool: 是否重新加载成功
        """
        self._logger.info("重新加载配置文件...")
        return self.load()

    def get_full_config(self) -> Dict[str, Any]:
        """获取完整配置字典

        Returns:
            Dict[str, Any]: 完整配置字典

        Raises:
            RuntimeError: 如果配置未加载
        """
        if self._full_config is None:
            raise RuntimeError("配置未加载，请先调用 load() 方法")
        return self._full_config

    def get_log_config(self) -> Dict[str, Any]:
        """获取日志配置

        Returns:
            Dict[str, Any]: 日志配置字典

        Raises:
            RuntimeError: 如果配置未加载
        """
        if self._full_config is None:
            raise RuntimeError("配置未加载，请先调用 load() 方法")
        return self._full_config.get("log", {})

    def get_scraper_config(self) -> Dict[str, Any]:
        """获取抓取器配置

        Returns:
            Dict[str, Any]: 抓取器配置字典

        Raises:
            RuntimeError: 如果配置未加载
        """
        if self._full_config is None:
            raise RuntimeError("配置未加载，请先调用 load() 方法")
        return self._full_config.get("scraper", {})

    def get_download_config(self) -> Dict[str, Any]:
        """获取下载器配置

        Returns:
            Dict[str, Any]: 下载器配置字典

        Raises:
            RuntimeError: 如果配置未加载
        """
        if self._full_config is None:
            raise RuntimeError("配置未加载，请先调用 load() 方法")
        return self._full_config.get("download", {})

    def get_parser_config(self) -> Dict[str, Any]:
        """获取解析器配置

        Returns:
            Dict[str, Any]: 解析器配置字典

        Raises:
            RuntimeError: 如果配置未加载
        """
        if self._full_config is None:
            raise RuntimeError("配置未加载，请先调用 load() 方法")
        return self._full_config.get("parser", {})

    def get_config_value(self, section: str, key: str, default: Any = None) -> Any:
        """获取配置值（支持嵌套访问，如 'scraper.start_page'）

        Args:
            section: 配置节名称（如 'scraper', 'download'）
            key: 配置键名（支持点号分隔的嵌套键，如 'timeout.page_load'）
            default: 默认值

        Returns:
            Any: 配置值，如果不存在则返回默认值

        Raises:
            RuntimeError: 如果配置未加载
        """
        if self._full_config is None:
            raise RuntimeError("配置未加载，请先调用 load() 方法")

        section_config = self._full_config.get(section, {})
        if not section_config:
            return default

        # 支持嵌套键访问（如 'timeout.page_load'）
        keys = key.split(".")
        value = section_config
        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
                if value is None:
                    return default
            else:
                return default

        return value

    def is_enabled(self, section: str) -> bool:
        """检查某个模块是否启用

        Args:
            section: 配置节名称（如 'scraper', 'download', 'parser'）

        Returns:
            bool: 是否启用

        Raises:
            RuntimeError: 如果配置未加载
        """
        if self._full_config is None:
            raise RuntimeError("配置未加载，请先调用 load() 方法")

        section_config = self._full_config.get(section, {})
        return section_config.get("enabled", True)

    def setup_loggers(self) -> None:
        """初始化所有模块的 logger

        使用当前加载的配置初始化所有模块的日志记录器。
        这是 setup_all_loggers() 的便捷方法。

        Raises:
            RuntimeError: 如果配置未加载
        """
        if self._full_config is None:
            raise RuntimeError("配置未加载，请先调用 load() 方法")
        setup_all_loggers(self._full_config)

    @property
    def config_path(self) -> Path:
        """获取配置文件路径"""
        return self._config_path

    @config_path.setter
    def config_path(self, value: Path):
        """设置配置文件路径"""
        self._config_path = Path(value).resolve()
