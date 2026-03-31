from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict

from .types import ScraperConfig


def extract_browser_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 中提取浏览器配置并转换为字典"""
    browser_config: Dict[str, Any] = {}

    if config.has_section("browser"):
        browser_config["headless"] = config.getboolean("browser", "headless", fallback=True)
        browser_config["slow_mo"] = config.getint("browser", "slow_mo", fallback=500)
        browser_config["viewport_width"] = config.getint("browser", "viewport_width", fallback=1920)
        browser_config["viewport_height"] = config.getint("browser", "viewport_height", fallback=1080)
        browser_config["locale"] = config.get("browser", "locale", fallback="zh-CN")
        browser_config["timezone"] = config.get("browser", "timezone", fallback="Asia/Shanghai")
        permissions_str = config.get("browser", "permissions", fallback="").strip()
        browser_config["permissions"] = [p.strip() for p in permissions_str.split(",") if p.strip()] if permissions_str else ["geolocation"]
        # 页面超时：config 为秒，Playwright 用毫秒
        browser_config["page_timeout"] = config.getint("browser", "page_timeout", fallback=60) * 1000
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
    browser_config["max_refresh_retries"] = config.getint("scraper", "max_refresh_retries", fallback=5)
    max_pages = config.getint("scraper", "max_pages", fallback=-1)
    thread_count = config.getint("scraper", "thread_count", fallback=10)
    save_dir = config.get("scraper", "save_dir", fallback="D:/projects/trials-spider/data/cde")
    file_batch_size = max(1, config.getint("scraper", "file_batch_size", fallback=100))
    name = config.get("scraper", "name")
    status_file = config.get(
        "scraper",
        "status_file",
        fallback="D:/projects/trials-spider/data/cde/update_status.json",
    )
    # url 字段已不再使用，代码中直接使用 CDE_TARGET_URL 常量
    # 这里保留一个占位值以满足 ScraperConfig 类型要求
    return ScraperConfig(
        name=name,
        browser_config=browser_config,
        url="",  # 不再使用，代码中直接使用 CDE_TARGET_URL
        thread_count=thread_count,
        save_dir=save_dir,
        max_pages=max_pages,
        file_batch_size=file_batch_size,
        status_file=status_file,
    )


def load_parser_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 加载解析配置（parser、database）。"""
    name = config.get("parser", "name")
    parser_dir_str = config.get("parser", "parser_dir", fallback="")
    ignore_file_str = config.get("parser", "ignore_file", fallback="D:\\projects\\trials-spider\\data\\cde\\.ignore")
    thread_count = max(1, config.getint("parser", "thread_count", fallback=1))
    db_batch_size = max(1, config.getint("parser", "db_batch_size", fallback=100))
    file_batch_size = max(1, config.getint("parser", "file_batch_size", fallback=100))

    database_path_str = config.get("database", "database_path", fallback="")
    create_if_not_exists = config.getboolean("database", "create_if_not_exists", fallback=True)
    use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
    busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)

    parser_dir = Path(parser_dir_str) if parser_dir_str else None
    database_path = Path(database_path_str) if database_path_str else None
    ignore_file = Path(ignore_file_str) if ignore_file_str else None

    return {
        "name": name,
        "parser_dir": parser_dir,
        "database_path": database_path,
        "ignore_file": ignore_file,
        "create_if_not_exists": create_if_not_exists,
        "use_wal_mode": use_wal_mode,
        "busy_timeout_ms": busy_timeout_ms,
        "thread_count": thread_count,
        "db_batch_size": db_batch_size,
        "file_batch_size": file_batch_size,
    }


def load_institution_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 加载机构提取 worker 配置（institution、database）。"""
    name = config.get("institution", "name", fallback="机构提取")
    thread_count = max(1, config.getint("institution", "thread_count", fallback=1))
    database_path_str = config.get("database", "database_path", fallback="")
    create_if_not_exists = config.getboolean("database", "create_if_not_exists", fallback=True)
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
    create_if_not_exists = config.getboolean("database", "create_if_not_exists", fallback=True)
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
    create_if_not_exists = config.getboolean("database", "create_if_not_exists", fallback=True)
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


def load_check_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 加载文件完整性检查 worker 配置（check）。"""
    name = config.get("check", "name", fallback="文件完整性检查")
    thread_count = max(1, config.getint("check", "thread_count", fallback=10))
    compare_dir = config.get("check", "compare_dir", fallback="")
    check_record_file = config.get("check", "check_record_file", fallback="check_record.json").strip()
    max_file_size = config.getint("check", "max_file_size", fallback=-1)
    return {
        "name": name,
        "thread_count": thread_count,
        "compare_dir": compare_dir,
        "check_record_file": check_record_file,
        "max_file_size": max_file_size,
    }


def load_compare_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 加载数据比较 worker 配置（compare、database）。"""
    name = config.get("compare", "name")
    thread_count = max(1, config.getint("compare", "thread_count", fallback=1))
    compare_dir = config.get("compare", "compare_dir", fallback="")
    compared_file = config.get("compare", "compared_file", fallback="history.json")
    database_path_str = config.get("database", "database_path", fallback="")
    create_if_not_exists = config.getboolean("database", "create_if_not_exists", fallback=True)
    use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
    busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)
    database_path = Path(database_path_str) if database_path_str else None
    return {
        "name": name,
        "thread_count": thread_count,
        "compare_dir": compare_dir,
        "compared_file": compared_file,
        "database_path": database_path,
        "create_if_not_exists": create_if_not_exists,
        "use_wal_mode": use_wal_mode,
        "busy_timeout_ms": busy_timeout_ms,
    }


def load_update_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 加载滚动更新 worker 配置（update、database）。"""
    name = config.get("update", "name", fallback="滚动更新")
    max_count = config.getint("update", "max_count", fallback=8000)
    thread_count = max(1, config.getint("update", "thread_count", fallback=1))
    save_dir = config.get("update", "save_dir", fallback="D:/projects/trials-spider/data/cde")
    status_file = config.get(
        "update",
        "status_file",
        fallback="D:/projects/trials-spider/data/cde/update_status.json",
    )
    growth_factor = config.getfloat("update", "growth_factor", fallback=1.2)
    file_batch_size = max(1, config.getint("update", "file_batch_size", fallback=100))
    database_path_str = config.get("database", "database_path", fallback="")
    create_if_not_exists = config.getboolean("database", "create_if_not_exists", fallback=True)
    use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
    busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)
    database_path = Path(database_path_str) if database_path_str else None
    return {
        "name": name,
        "max_count": max_count,
        "thread_count": thread_count,
        "save_dir": Path(save_dir),
        "status_file": Path(status_file),
        "growth_factor": growth_factor,
        "file_batch_size": file_batch_size,
        "database_path": database_path,
        "create_if_not_exists": create_if_not_exists,
        "use_wal_mode": use_wal_mode,
        "busy_timeout_ms": busy_timeout_ms,
    }


def load_archive_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 加载数据归档 worker 配置（archive、database）。"""
    name = config.get("archive", "name", fallback="数据归档")
    download_path = config.get("archive", "download_path", fallback="D:/projects/trials-spider/data/cde")
    compare_path = config.get(
        "archive",
        "compare_path",
        fallback="D:/projects/trials-spider/data/cde_compare",
    )
    status_file = config.get(
        "archive",
        "status_file",
        fallback="D:/projects/trials-spider/data/cde/archive_status.json",
    )
    database_path_str = config.get("database", "database_path", fallback="")
    create_if_not_exists = config.getboolean("database", "create_if_not_exists", fallback=True)
    use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
    busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)
    database_path = Path(database_path_str) if database_path_str else None
    return {
        "name": name,
        "download_path": Path(download_path),
        "compare_path": Path(compare_path),
        "status_file": Path(status_file),
        "database_path": database_path,
        "create_if_not_exists": create_if_not_exists,
        "use_wal_mode": use_wal_mode,
        "busy_timeout_ms": busy_timeout_ms,
    }


def load_unregister_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 加载注销记录检测 worker 配置（unregister、database）。"""
    name = config.get("unregister", "name", fallback="注销记录检测")
    compare_dir = config.get("unregister", "compare_dir", fallback="")
    database_path_str = config.get("database", "database_path", fallback="")
    create_if_not_exists = config.getboolean("database", "create_if_not_exists", fallback=True)
    use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)
    busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)
    database_path = Path(database_path_str) if database_path_str else None
    return {
        "name": name,
        "compare_dir": compare_dir,
        "database_path": database_path,
        "create_if_not_exists": create_if_not_exists,
        "use_wal_mode": use_wal_mode,
        "busy_timeout_ms": busy_timeout_ms,
    }


def load_merge_config(config: ConfigParser) -> Dict[str, Any]:
    """从 ConfigParser 加载文件合并 worker 配置（merge）。"""
    name = config.get("merge", "name", fallback="文件合并")
    merge_dir = config.get("merge", "merge_dir", fallback="")
    target_dir = config.get("merge", "target_dir", fallback="")
    return {
        "name": name,
        "merge_dir": Path(merge_dir) if merge_dir else None,
        "target_dir": Path(target_dir) if target_dir else None,
    }
