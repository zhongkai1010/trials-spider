import configparser
from pathlib import Path
from typing import Dict, Optional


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


# TODO #2: 配置字典传递过多 - 使用dataclass或TypedDict定义配置结构
# TODO #23: 配置验证不足 - 添加配置验证，确保配置值合理
# TODO #24: 配置默认值分散 - 集中管理默认配置
def build_config(
    config: configparser.ConfigParser, config_path: Optional[Path] = None
) -> Dict:
    """
    从配置文件中提取下载任务相关配置。

    根据 config.ini 文件结构，从以下部分读取配置：
    - [download] - base_url, max_workers, download_path, database_path, use_wal_mode, db_batch_enabled, page_size, timeout_page_load, timeout_page_load_download, page_load_strategy
    - [browser] - 所有浏览器相关配置

    Args:
        config: ConfigParser 对象
        config_path: 配置文件路径（可选），用于解析相对路径

    Returns:
        dict: 下载任务配置字典
    """
    download_config = {}

    # 从 [download] 部分读取下载配置
    if config.has_section("download"):
        download_config["base_url"] = config.get(
            "download", "base_url", fallback="https://www.chictr.org.cn/showproj.html"
        )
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

        # 处理 database_path（相对路径转换为绝对路径）
        database_path_str = config.get("download", "database_path", fallback="").strip()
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
            "download", "use_wal_mode", fallback=True
        )
        download_config["db_batch_enabled"] = config.getboolean(
            "download", "db_batch_enabled", fallback=True
        )
        download_config["page_size"] = config.getint(
            "download", "page_size", fallback=10
        )
        download_config["timeout_page_load"] = config.getint(
            "download", "timeout_page_load", fallback=10000
        )
        download_config["timeout_page_load_download"] = config.getint(
            "download", "timeout_page_load_download", fallback=30000
        )
        download_config["page_load_strategy"] = config.get(
            "download", "page_load_strategy", fallback="networkidle"
        )
    else:
        # 默认下载配置
        download_config["base_url"] = "https://www.chictr.org.cn/showproj.html"
        download_config["max_workers"] = 10
        download_config["download_path"] = Path("")
        download_config["database_path"] = Path("")
        download_config["use_wal_mode"] = True
        download_config["db_batch_enabled"] = True
        download_config["page_size"] = 10
        download_config["timeout_page_load"] = 10000
        download_config["timeout_page_load_download"] = 30000
        download_config["page_load_strategy"] = "networkidle"

    # 从 [browser] 部分读取浏览器配置
    if config.has_section("browser"):
        download_config["headless"] = config.getboolean(
            "browser", "headless", fallback=True
        )
        download_config["slow_mo"] = config.getint("browser", "slow_mo", fallback=0)
        download_config["viewport_width"] = config.getint(
            "browser", "viewport_width", fallback=1920
        )
        download_config["viewport_height"] = config.getint(
            "browser", "viewport_height", fallback=1080
        )
        user_agent = config.get("browser", "user_agent", fallback="").strip()
        download_config["user_agent"] = user_agent if user_agent else ""
        download_config["locale"] = config.get("browser", "locale", fallback="zh-CN")
        download_config["timezone"] = config.get(
            "browser", "timezone", fallback="Asia/Shanghai"
        )
        permissions_str = config.get("browser", "permissions", fallback="").strip()
        download_config["permissions"] = (
            [p.strip() for p in permissions_str.split(",") if p.strip()]
            if permissions_str
            else []
        )
    else:
        # 默认浏览器配置
        download_config["headless"] = True
        download_config["slow_mo"] = 0
        download_config["viewport_width"] = 1920
        download_config["viewport_height"] = 1080
        download_config["user_agent"] = ""
        download_config["locale"] = "zh-CN"
        download_config["timezone"] = "Asia/Shanghai"
        download_config["permissions"] = []

    return download_config
