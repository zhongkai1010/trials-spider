from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict

from .types import ScraperConfig


def extract_browser_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 中提取浏览器配置并转换为字典"""
    browser_config: Dict[str, Any] = {}

    if config.has_section("browser"):
        browser_config["headless"] = config.getboolean(
            "browser", "headless", fallback=True
        )
        browser_config["slow_mo"] = config.getint("browser", "slow_mo", fallback=500)
        browser_config["viewport_width"] = config.getint(
            "browser", "viewport_width", fallback=1920
        )
        browser_config["viewport_height"] = config.getint(
            "browser", "viewport_height", fallback=1080
        )
        browser_config["locale"] = config.get("browser", "locale", fallback="zh-CN")
        browser_config["timezone"] = config.get(
            "browser", "timezone", fallback="Asia/Shanghai"
        )
        permissions_str = config.get("browser", "permissions", fallback="").strip()
        browser_config["permissions"] = (
            [p.strip() for p in permissions_str.split(",") if p.strip()]
            if permissions_str
            else ["geolocation"]
        )
        # 页面超时：config 为秒，Playwright 用毫秒
        browser_config["page_timeout"] = (
            config.getint("browser", "page_timeout", fallback=60) * 1000
        )
    else:
        # 默认浏览器配置
        browser_config["headless"] = True
        browser_config["slow_mo"] = 500
        browser_config["viewport_width"] = 1920
        browser_config["viewport_height"] = 1080
        browser_config["locale"] = "zh-CN"
        browser_config["timezone"] = "Asia/Shanghai"
        browser_config["permissions"] = ["geolocation"]
        browser_config["page_timeout"] = 60000

    return browser_config


def load_scraper_config(config: ConfigParser) -> ScraperConfig:
    """从 ConfigParser 加载并合并抓取配置（浏览器、scraper）。"""
    browser_config = extract_browser_config(config)
    browser_config["max_refresh_retries"] = config.getint(
        "scraper", "max_refresh_retries", fallback=5
    )
    max_pages = config.getint("scraper", "max_pages", fallback=-1)
    url = config.get(
        "browser",
        "target_url",
        fallback="http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml",
    )
    thread_count = config.getint("scraper", "thread_count", fallback=10)
    save_dir = config.get(
        "scraper", "save_dir", fallback="D:/projects/spider-trials/data/cde"
    )
    name = config.get("scraper", "name")
    return ScraperConfig(
        name=name,
        browser_config=browser_config,
        url=url,
        thread_count=thread_count,
        save_dir=save_dir,
        max_pages=max_pages,
    )


def load_parser_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 加载解析配置（parser、database）。"""
    name = config.get("parser", "name")
    parser_dir_str = config.get("parser", "parser_dir", fallback="")
    save_dir_str = config.get("parser", "save_dir", fallback="")
    delete_source_file = config.getboolean(
        "parser", "delete_source_file", fallback=False
    )
    sort_by = config.get("parser", "sort_by", fallback="name")
    sort_order = config.get("parser", "sort_order", fallback="asc")
    thread_count = max(1, config.getint("parser", "thread_count", fallback=1))

    database_path_str = config.get("database", "database_path", fallback="")
    create_if_not_exists = config.getboolean(
        "database", "create_if_not_exists", fallback=True
    )
    use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
    busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)

    parser_dir = Path(parser_dir_str) if parser_dir_str else None
    database_path = Path(database_path_str) if database_path_str else None
    save_dir = Path(save_dir_str) if save_dir_str else None

    return {
        "name": name,
        "parser_dir": parser_dir,
        "database_path": database_path,
        "save_dir": save_dir,
        "delete_source_file": delete_source_file,
        "create_if_not_exists": create_if_not_exists,
        "use_wal_mode": use_wal_mode,
        "busy_timeout_ms": busy_timeout_ms,
        "sort_by": sort_by,
        "sort_order": sort_order,
        "thread_count": thread_count,
    }


def load_institution_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 加载机构提取 worker 配置（institution、database）。"""
    name = config.get("institution", "name", fallback="机构提取")
    thread_count = max(1, config.getint("institution", "thread_count", fallback=1))
    database_path_str = config.get("database", "database_path", fallback="")
    create_if_not_exists = config.getboolean(
        "database", "create_if_not_exists", fallback=True
    )
    use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
    busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)
    database_path = Path(database_path_str) if database_path_str else None
    return {
        "name": name,
        "thread_count": thread_count,
        "database_path": database_path,
        "create_if_not_exists": create_if_not_exists,
        "use_wal_mode": use_wal_mode,
        "busy_timeout_ms": busy_timeout_ms,
    }


def load_investigator_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 加载研究者提取 worker 配置（investigator、database）。"""
    name = config.get("investigator", "name", fallback="研究者提取")
    thread_count = max(1, config.getint("investigator", "thread_count", fallback=1))
    database_path_str = config.get("database", "database_path", fallback="")
    create_if_not_exists = config.getboolean(
        "database", "create_if_not_exists", fallback=True
    )
    use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
    busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)
    database_path = Path(database_path_str) if database_path_str else None
    return {
        "name": name,
        "thread_count": thread_count,
        "database_path": database_path,
        "create_if_not_exists": create_if_not_exists,
        "use_wal_mode": use_wal_mode,
        "busy_timeout_ms": busy_timeout_ms,
    }


def load_sponsor_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 加载申办方提取 worker 配置（sponsor、database）。"""
    name = config.get("sponsor", "name", fallback="申办方提取")
    thread_count = max(1, config.getint("sponsor", "thread_count", fallback=1))
    database_path_str = config.get("database", "database_path", fallback="")
    create_if_not_exists = config.getboolean(
        "database", "create_if_not_exists", fallback=True
    )
    use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
    busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)
    database_path = Path(database_path_str) if database_path_str else None
    return {
        "name": name,
        "thread_count": thread_count,
        "database_path": database_path,
        "create_if_not_exists": create_if_not_exists,
        "use_wal_mode": use_wal_mode,
        "busy_timeout_ms": busy_timeout_ms,
    }


def load_compare_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 加载数据比较 worker 配置（compare、database）。"""
    name = config.get("compare", "name")
    thread_count = max(1, config.getint("compare", "thread_count", fallback=1))
    database_path_str = config.get("database", "database_path", fallback="")
    create_if_not_exists = config.getboolean(
        "database", "create_if_not_exists", fallback=True
    )
    use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
    busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)
    database_path = Path(database_path_str) if database_path_str else None
    return {
        "name": name,
        "thread_count": thread_count,
        "database_path": database_path,
        "create_if_not_exists": create_if_not_exists,
        "use_wal_mode": use_wal_mode,
        "busy_timeout_ms": busy_timeout_ms,
    }


def load_update_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 加载滚动更新 worker 配置（update、database）。"""
    name = config.get("update", "name", fallback="滚动更新")
    max_pages = config.getint("update", "max_pages", fallback=-1)
    thread_count = max(1, config.getint("update", "thread_count", fallback=1))
    save_dir = config.get(
        "update", "save_dir", fallback="D:/projects/spider-trials/data/cde"
    )
    target_url = config.get(
        "update",
        "target_url",
        fallback="http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml",
    )
    database_path_str = config.get("database", "database_path", fallback="")
    create_if_not_exists = config.getboolean(
        "database", "create_if_not_exists", fallback=True
    )
    use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
    busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)
    database_path = Path(database_path_str) if database_path_str else None
    return {
        "name": name,
        "max_pages": max_pages,
        "thread_count": thread_count,
        "save_dir": Path(save_dir),
        "target_url": target_url,
        "database_path": database_path,
        "create_if_not_exists": create_if_not_exists,
        "use_wal_mode": use_wal_mode,
        "busy_timeout_ms": busy_timeout_ms,
    }
