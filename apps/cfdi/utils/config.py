"""配置读取模块（CFDI 统一版）

提供配置文件读取和解析功能，供 apps/cfdi 使用。
"""

import configparser
import logging
from pathlib import Path
from typing import Any, Dict, Optional


def load_config(config_path: Path, encoding: str = "utf-8") -> configparser.ConfigParser:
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


def load_scraper_config(config: configparser.ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 加载抓取配置（scraper、api、database、drug、medical_device）。"""
    cfg: Dict[str, Any] = {}

    # 从 [scraper] 部分读取
    if config.has_section("scraper"):
        cfg["name"] = config.get("scraper", "name", fallback="数据抓取")
        cfg["enabled"] = config.getboolean("scraper", "enabled", fallback=True)
    else:
        cfg["name"] = "数据抓取"
        cfg["enabled"] = True

    # 从 [api] 部分读取
    if config.has_section("api"):
        cfg["base_url"] = config.get("api", "base_url", fallback="https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do")
        cfg["retry_count"] = config.getint("api", "retry_count", fallback=3)
        cfg["request_delay"] = config.getfloat("api", "request_delay", fallback=1.0)
        cfg["timeout"] = config.getfloat("api", "timeout", fallback=30.0)
        cfg["user_agent"] = config.get("api", "user_agent", fallback="")
        cfg["referer"] = config.get("api", "referer", fallback="")
    else:
        cfg["base_url"] = "https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do"
        cfg["retry_count"] = 3
        cfg["request_delay"] = 1.0
        cfg["timeout"] = 30.0
        cfg["user_agent"] = ""
        cfg["referer"] = ""

    # 从 [database] 部分读取
    if config.has_section("database"):
        database_path_str = config.get("database", "database_path", fallback="").strip()
        if database_path_str:
            database_path = Path(database_path_str)
            if not database_path.is_absolute():
                # 相对路径需要转换为绝对路径（相对于配置文件所在目录）
                config_dir = Path(config.get("DEFAULT", "_config_dir", fallback="."))
                database_path = (config_dir / database_path).resolve()
            cfg["database_path"] = database_path
        else:
            cfg["database_path"] = Path("")
        cfg["create_if_not_exists"] = config.getboolean("database", "create_if_not_exists", fallback=True)
        cfg["use_wal_mode"] = config.getboolean("database", "use_wal_mode", fallback=True)
        cfg["busy_timeout_ms"] = config.getint("database", "busy_timeout_ms", fallback=30000)
    else:
        cfg["database_path"] = Path("")
        cfg["create_if_not_exists"] = True
        cfg["use_wal_mode"] = True
        cfg["busy_timeout_ms"] = 30000

    # 从 [drug] 部分读取
    if config.has_section("drug"):
        cfg["drug_start_page"] = config.getint("drug", "start_page", fallback=1)
        cfg["drug_page_size"] = config.getint("drug", "page_size", fallback=100)
    else:
        cfg["drug_start_page"] = 1
        cfg["drug_page_size"] = 100

    # 从 [medical_device] 部分读取
    if config.has_section("medical_device"):
        cfg["medical_start_page"] = config.getint("medical_device", "start_page", fallback=1)
        cfg["medical_page_size"] = config.getint("medical_device", "page_size", fallback=100)
    else:
        cfg["medical_start_page"] = 1
        cfg["medical_page_size"] = 100

    return cfg


def load_parser_config(config: configparser.ConfigParser, config_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    从配置文件中提取解析任务相关配置。

    Args:
        config: ConfigParser 对象
        config_path: 配置文件路径（可选），用于解析相对路径

    Returns:
        dict: 解析配置字典
    """
    # 从 [parser] 部分读取解析配置
    if config.has_section("parser"):
        cfg_name = config.get("parser", "name", fallback="数据解析")
        cfg_enabled = config.getboolean("parser", "enabled", fallback=True)

        # 处理 html_dir（相对路径转换为绝对路径）
        html_dir_str = config.get("parser", "html_dir", fallback="").strip()
        if html_dir_str:
            if config_path:
                config_dir = config_path.parent
            else:
                config_dir = Path.cwd()
            html_dir = (config_dir / html_dir_str).resolve()
        else:
            html_dir = Path("")

        # 处理 ignore_file（相对路径转换为绝对路径）
        ignore_file_str = config.get("parser", "ignore_file", fallback="").strip()
        if ignore_file_str:
            if config_path:
                config_dir = config_path.parent
            else:
                config_dir = Path.cwd()
            ignore_file = (config_dir / ignore_file_str).resolve()
        else:
            ignore_file = None

        # 处理 thread_count
        thread_count_str = config.get("parser", "thread_count", fallback="").strip()
        if thread_count_str.lower() in ("none", "null", ""):
            thread_count = None
        else:
            try:
                thread_count = config.getint("parser", "thread_count")
            except (ValueError, configparser.NoOptionError):
                thread_count = None
    else:
        cfg_name = "数据解析"
        cfg_enabled = True
        html_dir = Path("")
        ignore_file = None
        thread_count = None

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

        use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
        busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)
    else:
        database_path = Path("")
        use_wal_mode = True
        busy_timeout_ms = 30000

    return {
        "html_dir": html_dir,
        "database_path": database_path,
        "ignore_file": ignore_file,
        "thread_count": thread_count,
        "use_wal_mode": use_wal_mode,
        "busy_timeout_ms": busy_timeout_ms,
    }


def load_download_config(config: configparser.ConfigParser, config_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    从配置文件中提取下载任务相关配置。

    Args:
        config: ConfigParser 对象
        config_path: 配置文件路径（可选），用于解析相对路径

    Returns:
        dict: 下载任务配置字典
    """
    download_config: Dict[str, Any] = {}

    # 从 [download] 部分读取
    if config.has_section("download"):
        download_config["name"] = config.get("download", "name", fallback="数据下载")
        download_config["enabled"] = config.getboolean("download", "enabled", fallback=True)
        download_config["thread_count"] = config.getint("download", "thread_count", fallback=10)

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

        download_config["timeout"] = config.getfloat("download", "timeout", fallback=30.0)
        download_config["max_download_count"] = config.getint("download", "max_download_count", fallback=500)
    else:
        download_config["name"] = "数据下载"
        download_config["enabled"] = True
        download_config["thread_count"] = 10
        download_config["download_path"] = Path("")
        download_config["timeout"] = 30.0
        download_config["max_download_count"] = 500

    # 从 [api] 部分读取 API 配置
    if config.has_section("api"):
        download_config["base_url"] = config.get("api", "base_url", fallback="https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do")
        download_config["retry_count"] = config.getint("api", "retry_count", fallback=3)
        download_config["request_delay"] = config.getfloat("api", "request_delay", fallback=1.0)
    else:
        download_config["base_url"] = "https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do"
        download_config["retry_count"] = 3
        download_config["request_delay"] = 1.0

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

        download_config["use_wal_mode"] = config.getboolean("database", "use_wal_mode", fallback=True)
        download_config["busy_timeout_ms"] = config.getint("database", "busy_timeout_ms", fallback=30000)
    else:
        download_config["database_path"] = Path("")
        download_config["use_wal_mode"] = True
        download_config["busy_timeout_ms"] = 30000

    return download_config


def load_database_config(config: configparser.ConfigParser, config_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    从配置文件中提取数据库配置（通用函数）。

    Args:
        config: ConfigParser 对象
        config_path: 配置文件路径（可选），用于解析相对路径

    Returns:
        dict: 数据库配置字典，包含 database_path, create_if_not_exists, use_wal_mode
    """
    database_config: Dict[str, Any] = {}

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
        database_config["database_path"] = database_path
        database_config["create_if_not_exists"] = config.getboolean("database", "create_if_not_exists", fallback=True)
        database_config["use_wal_mode"] = config.getboolean("database", "use_wal_mode", fallback=True)
        database_config["busy_timeout_ms"] = config.getint("database", "busy_timeout_ms", fallback=30000)
    else:
        database_config["database_path"] = Path("")
        database_config["create_if_not_exists"] = True
        database_config["use_wal_mode"] = True
        database_config["busy_timeout_ms"] = 30000

    return database_config


def load_address_config(config: configparser.ConfigParser, config_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    从配置文件中提取地址解析任务相关配置（数据库配置 + [address] 的 thread_count）。

    Args:
        config: ConfigParser 对象
        config_path: 配置文件路径（可选），用于解析相对路径

    Returns:
        dict: 数据库配置与 thread_count 的合并结果
    """
    database_config = load_database_config(config, config_path)
    if config.has_section("address"):
        thread_count = config.getint("address", "thread_count", fallback=1)
    else:
        thread_count = 1
    thread_count = max(1, thread_count)
    return {**database_config, "thread_count": thread_count}


def load_inspection_config(config: configparser.ConfigParser, config_path: Optional[Path] = None) -> Dict[str, Any]:
    """从配置中提取监督检查数据同步相关配置（数据库配置 + [inspection] 的 thread_count）。"""
    database_config = load_database_config(config, config_path)
    thread_count = config.getint("inspection", "thread_count", fallback=1) if config.has_section("inspection") else 1
    return {**database_config, "thread_count": max(1, thread_count)}


def load_investigator_config(config: configparser.ConfigParser, config_path: Optional[Path] = None) -> Dict[str, Any]:
    """从配置中提取研究者数据同步相关配置（数据库配置 + [investigator] 的 thread_count）。"""
    database_config = load_database_config(config, config_path)
    thread_count = config.getint("investigator", "thread_count", fallback=1) if config.has_section("investigator") else 1
    return {**database_config, "thread_count": max(1, thread_count)}


def load_province_config(config: configparser.ConfigParser, config_path: Optional[Path] = None) -> Dict[str, Any]:
    """从配置中提取省份补全相关配置（数据库配置 + [province] 的 thread_count）。"""
    database_config = load_database_config(config, config_path)
    thread_count = config.getint("province", "thread_count", fallback=1) if config.has_section("province") else 1
    return {**database_config, "thread_count": max(1, thread_count)}


def load_update_config(config: configparser.ConfigParser, config_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    从配置文件中提取数据更新任务相关配置。

    Args:
        config: ConfigParser 对象
        config_path: 配置文件路径（可选），用于解析相对路径

    Returns:
        dict: 数据更新任务配置字典
    """
    update_config: Dict[str, Any] = {}

    # 从 [update] 部分读取
    if config.has_section("update"):
        update_config["name"] = config.get("update", "name", fallback="数据更新")
        update_config["enabled"] = config.getboolean("update", "enabled", fallback=True)
        update_config["thread_count"] = config.getint("update", "thread_count", fallback=5)

        # 处理 download_path（相对路径转换为绝对路径）
        download_path_str = config.get("update", "download_path", fallback="").strip()
        if download_path_str:
            if config_path:
                config_dir = config_path.parent
            else:
                config_dir = Path.cwd()
            download_path = (config_dir / download_path_str).resolve()
        else:
            download_path = Path("")
        update_config["download_path"] = download_path

        update_config["timeout"] = config.getfloat("update", "timeout", fallback=240.0)
        update_config["max_page_count"] = config.getint("update", "max_page_count", fallback=500)
    else:
        update_config["name"] = "数据更新"
        update_config["enabled"] = True
        update_config["thread_count"] = 5
        update_config["download_path"] = Path("")
        update_config["timeout"] = 240.0
        update_config["max_page_count"] = 500

    # 从 [api] 部分读取 API 配置
    if config.has_section("api"):
        update_config["base_url"] = config.get("api", "base_url", fallback="https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do")
        update_config["retry_count"] = config.getint("api", "retry_count", fallback=3)
        update_config["request_delay"] = config.getfloat("api", "request_delay", fallback=1.0)
    else:
        update_config["base_url"] = "https://beian.cfdi.org.cn/CTMDS/pub/PUB010100.do"
        update_config["retry_count"] = 3
        update_config["request_delay"] = 1.0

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
        update_config["database_path"] = database_path

        update_config["use_wal_mode"] = config.getboolean("database", "use_wal_mode", fallback=True)
        update_config["busy_timeout_ms"] = config.getint("database", "busy_timeout_ms", fallback=30000)
    else:
        update_config["database_path"] = Path("")
        update_config["use_wal_mode"] = True
        update_config["busy_timeout_ms"] = 30000

    return update_config


def initialize_database_if_needed(
    logger: logging.Logger,
    config: configparser.ConfigParser,
    init_database: bool,
    config_path: Optional[Path] = None,
) -> Optional[str]:
    """
    统一的数据库初始化逻辑。

    Args:
        logger: 日志对象
        config: ConfigParser 对象
        init_database: 是否初始化数据库
        config_path: 配置文件路径（可选），用于解析相对路径

    Returns:
        数据库路径字符串，如果初始化失败或路径为空则返回 None
    """
    from database.db import initialize_database_and_table

    database_config = load_database_config(config, config_path)
    database_path = database_config.get("database_path")

    if not database_path or not str(database_path).strip():
        logger.error("  数据库路径不能为空")
        return None

    if not init_database:
        logger.info("  跳过数据库初始化")
        return str(database_path)

    try:
        database_path_str = initialize_database_and_table(
            logger=logger,
            database_path=database_path,
            create_if_not_exists=database_config.get("create_if_not_exists", True),
            use_wal_mode=database_config.get("use_wal_mode", True),
            busy_timeout_ms=database_config.get("busy_timeout_ms", 30000),
        )
        logger.info("  数据库初始化成功，路径=%s", database_path_str)
        return database_path_str
    except RuntimeError as exc:
        logger.error("  数据库初始化失败: %s", str(exc))
        return None
