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


def get_thread_max_workers(config: configparser.ConfigParser, default: int = 10) -> int:
    """
    从配置中读取线程池的 max_workers 配置。

    Args:
        config: ConfigParser 对象
        default: 默认线程数

    Returns:
        int: 线程池大小
    """
    if not config.has_section("thread"):
        return default
    return config.getint("thread", "max_workers", fallback=default)


# TODO #2: 配置字典传递过多 - 使用dataclass或TypedDict定义配置结构
# TODO #23: 配置验证不足 - 添加配置验证，确保配置值合理
# TODO #24: 配置默认值分散 - 集中管理默认配置
def build_config(
    config: configparser.ConfigParser, config_path: Optional[Path] = None
) -> Dict:
    """
    从配置文件中提取抓取任务相关配置。

    根据 config.ini 文件结构，从以下部分读取配置：
    - [task] - start_page, end_page
    - [thread] - max_workers
    - [database] - database_path, use_wal_mode, db_batch_enabled
    - [browser] - 所有浏览器相关配置

    Args:
        config: ConfigParser 对象
        config_path: 配置文件路径（可选），用于解析相对路径

    Returns:
        dict: 抓取任务配置字典
    """
    scraper_config = {}

    # 默认启用
    scraper_config["enabled"] = True

    # 从 [task] 部分读取任务配置
    if config.has_section("task"):
        scraper_config["start_page"] = config.getint("task", "start_page", fallback=1)
        scraper_config["end_page"] = config.getint("task", "end_page", fallback=10)
    else:
        scraper_config["start_page"] = 1
        scraper_config["end_page"] = 10

    # 从 [thread] 部分读取线程配置
    if config.has_section("thread"):
        scraper_config["max_workers"] = config.getint(
            "thread", "max_workers", fallback=5
        )
    else:
        scraper_config["max_workers"] = 5

    # 从 [database] 部分读取数据库配置
    if config.has_section("database"):
        database_path_str = config.get("database", "database_path", fallback="").strip()
        if database_path_str:
            # 将相对路径转换为绝对路径（相对于配置文件所在目录）
            if config_path:
                config_dir = config_path.parent
            else:
                config_dir = Path.cwd()
            database_path = (config_dir / database_path_str).resolve()
        else:
            database_path = Path("")
        scraper_config["database_path"] = database_path
        scraper_config["use_wal_mode"] = config.getboolean(
            "database", "use_wal_mode", fallback=True
        )
        scraper_config["db_batch_enabled"] = config.getboolean(
            "database", "db_batch_enabled", fallback=True
        )
    else:
        scraper_config["database_path"] = Path("")
        scraper_config["use_wal_mode"] = True
        scraper_config["db_batch_enabled"] = True

    # 从 [browser] 部分读取浏览器配置
    if config.has_section("browser"):
        scraper_config["base_url"] = config.get("browser", "base_url", fallback="")
        scraper_config["headless"] = config.getboolean(
            "browser", "headless", fallback=True
        )
        scraper_config["slow_mo"] = config.getint("browser", "slow_mo", fallback=0)
        scraper_config["viewport_width"] = config.getint(
            "browser", "viewport_width", fallback=1920
        )
        scraper_config["viewport_height"] = config.getint(
            "browser", "viewport_height", fallback=1080
        )
        user_agent = config.get("browser", "user_agent", fallback="").strip()
        scraper_config["user_agent"] = user_agent if user_agent else ""
        scraper_config["locale"] = config.get("browser", "locale", fallback="zh-CN")
        scraper_config["timezone"] = config.get(
            "browser", "timezone", fallback="Asia/Shanghai"
        )
        permissions_str = config.get("browser", "permissions", fallback="").strip()
        scraper_config["permissions"] = (
            [p.strip() for p in permissions_str.split(",") if p.strip()]
            if permissions_str
            else []
        )
        scraper_config["sleep_page_load_delay"] = config.getfloat(
            "browser", "sleep_page_load_delay", fallback=1.0
        )
        scraper_config["timeout_page_load"] = config.getint(
            "browser", "timeout_page_load", fallback=10000
        )
        scraper_config["timeout_table_visible"] = config.getint(
            "browser", "timeout_table_visible", fallback=10000
        )
        scraper_config["timeout_row_visible"] = config.getint(
            "browser", "timeout_row_visible", fallback=5000
        )
        scraper_config["timeout_cell_text"] = config.getint(
            "browser", "timeout_cell_text", fallback=3000
        )
        scraper_config["timeout_element_attribute"] = config.getint(
            "browser", "timeout_element_attribute", fallback=3000
        )
        scraper_config["page_load_strategy"] = config.get(
            "browser", "page_load_strategy", fallback="networkidle"
        )
    else:
        # 默认浏览器配置
        scraper_config["base_url"] = ""
        scraper_config["headless"] = True
        scraper_config["slow_mo"] = 0
        scraper_config["viewport_width"] = 1920
        scraper_config["viewport_height"] = 1080
        scraper_config["user_agent"] = ""
        scraper_config["locale"] = "zh-CN"
        scraper_config["timezone"] = "Asia/Shanghai"
        scraper_config["permissions"] = []
        scraper_config["sleep_page_load_delay"] = 1.0
        scraper_config["timeout_page_load"] = 10000
        scraper_config["timeout_table_visible"] = 10000
        scraper_config["timeout_row_visible"] = 5000
        scraper_config["timeout_cell_text"] = 3000
        scraper_config["timeout_element_attribute"] = 3000
        scraper_config["page_load_strategy"] = "networkidle"

    return scraper_config
