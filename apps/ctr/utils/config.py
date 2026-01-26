"""CTR 配置加载。"""

import configparser
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict


# scraper 默认值
DEFAULT_START_PAGE = 1
DEFAULT_END_PAGE = 10
DEFAULT_MAX_WORKERS = 5
DEFAULT_USE_WAL_MODE = True
DEFAULT_DB_BATCH_ENABLED = True
DEFAULT_HEADLESS = True
DEFAULT_SLOW_MO = 0
DEFAULT_VIEWPORT_WIDTH = 1920
DEFAULT_VIEWPORT_HEIGHT = 1080
DEFAULT_LOCALE = "zh-CN"
DEFAULT_TIMEZONE = "Asia/Shanghai"
DEFAULT_SLEEP_PAGE_LOAD_DELAY = 1.0
DEFAULT_TIMEOUT_PAGE_LOAD = 10000
DEFAULT_TIMEOUT_TABLE_VISIBLE = 10000
DEFAULT_TIMEOUT_ROW_VISIBLE = 5000
DEFAULT_TIMEOUT_CELL_TEXT = 3000
DEFAULT_TIMEOUT_ELEMENT_ATTRIBUTE = 3000
DEFAULT_PAGE_LOAD_STRATEGY = "networkidle"


class ScraperConfig(TypedDict, total=False):
    """抓取任务配置。"""

    start_page: int
    end_page: int
    max_workers: int
    database_path: Path
    use_wal_mode: bool
    create_if_not_exists: bool
    busy_timeout_ms: int
    db_batch_enabled: bool
    base_url: str
    headless: bool
    slow_mo: int
    viewport_width: int
    viewport_height: int
    user_agent: str
    locale: str
    timezone: str
    permissions: List[str]
    sleep_page_load_delay: float
    timeout_page_load: int
    timeout_table_visible: int
    timeout_row_visible: int
    timeout_cell_text: int
    timeout_element_attribute: int
    page_load_strategy: str


def _resolve_path(config_path: Optional[Path], raw: str) -> Path:
    base = (config_path.parent if config_path else Path.cwd())
    return (base / raw).resolve() if raw and str(raw).strip() else Path("")


def load_scraper_config(
    config: configparser.ConfigParser,
    config_path: Optional[Path] = None,
) -> ScraperConfig:
    """从 config 加载 scraper 相关配置（[scraper]、[database]、[browser]）。"""
    cfg: ScraperConfig = {}

    if config.has_section("scraper"):
        cfg["start_page"] = config.getint("scraper", "start_page", fallback=DEFAULT_START_PAGE)
        cfg["end_page"] = config.getint("scraper", "end_page", fallback=DEFAULT_END_PAGE)
        cfg["max_workers"] = config.getint("scraper", "max_workers", fallback=DEFAULT_MAX_WORKERS)
    else:
        cfg["start_page"] = DEFAULT_START_PAGE
        cfg["end_page"] = DEFAULT_END_PAGE
        cfg["max_workers"] = DEFAULT_MAX_WORKERS

    if config.has_section("database"):
        raw = config.get("database", "database_path", fallback="").strip()
        cfg["database_path"] = _resolve_path(config_path, raw) if raw else Path("")
        cfg["use_wal_mode"] = config.getboolean("database", "use_wal_mode", fallback=DEFAULT_USE_WAL_MODE)
        cfg["create_if_not_exists"] = config.getboolean("database", "create_if_not_exists", fallback=True)
        cfg["busy_timeout_ms"] = config.getint("database", "busy_timeout_ms", fallback=30000)
        cfg["db_batch_enabled"] = config.getboolean("database", "db_batch_enabled", fallback=DEFAULT_DB_BATCH_ENABLED)
    else:
        cfg["database_path"] = Path("")
        cfg["use_wal_mode"] = DEFAULT_USE_WAL_MODE
        cfg["create_if_not_exists"] = True
        cfg["busy_timeout_ms"] = 30000
        cfg["db_batch_enabled"] = DEFAULT_DB_BATCH_ENABLED

    if config.has_section("browser"):
        cfg["base_url"] = config.get("browser", "base_url", fallback="")
        cfg["headless"] = config.getboolean("browser", "headless", fallback=DEFAULT_HEADLESS)
        cfg["slow_mo"] = config.getint("browser", "slow_mo", fallback=DEFAULT_SLOW_MO)
        cfg["viewport_width"] = config.getint("browser", "viewport_width", fallback=DEFAULT_VIEWPORT_WIDTH)
        cfg["viewport_height"] = config.getint("browser", "viewport_height", fallback=DEFAULT_VIEWPORT_HEIGHT)
        ua = config.get("browser", "user_agent", fallback="").strip()
        cfg["user_agent"] = ua or ""
        cfg["locale"] = config.get("browser", "locale", fallback=DEFAULT_LOCALE)
        cfg["timezone"] = config.get("browser", "timezone", fallback=DEFAULT_TIMEZONE)
        perm = config.get("browser", "permissions", fallback="").strip()
        cfg["permissions"] = [p.strip() for p in perm.split(",") if p.strip()] if perm else []
        cfg["sleep_page_load_delay"] = config.getfloat("browser", "sleep_page_load_delay", fallback=DEFAULT_SLEEP_PAGE_LOAD_DELAY)
        cfg["timeout_page_load"] = config.getint("browser", "timeout_page_load", fallback=DEFAULT_TIMEOUT_PAGE_LOAD)
        cfg["timeout_table_visible"] = config.getint("browser", "timeout_table_visible", fallback=DEFAULT_TIMEOUT_TABLE_VISIBLE)
        cfg["timeout_row_visible"] = config.getint("browser", "timeout_row_visible", fallback=DEFAULT_TIMEOUT_ROW_VISIBLE)
        cfg["timeout_cell_text"] = config.getint("browser", "timeout_cell_text", fallback=DEFAULT_TIMEOUT_CELL_TEXT)
        cfg["timeout_element_attribute"] = config.getint("browser", "timeout_element_attribute", fallback=DEFAULT_TIMEOUT_ELEMENT_ATTRIBUTE)
        cfg["page_load_strategy"] = config.get("browser", "page_load_strategy", fallback=DEFAULT_PAGE_LOAD_STRATEGY)
    else:
        cfg["base_url"] = ""
        cfg["headless"] = DEFAULT_HEADLESS
        cfg["slow_mo"] = DEFAULT_SLOW_MO
        cfg["viewport_width"] = DEFAULT_VIEWPORT_WIDTH
        cfg["viewport_height"] = DEFAULT_VIEWPORT_HEIGHT
        cfg["user_agent"] = ""
        cfg["locale"] = DEFAULT_LOCALE
        cfg["timezone"] = DEFAULT_TIMEZONE
        cfg["permissions"] = []
        cfg["sleep_page_load_delay"] = DEFAULT_SLEEP_PAGE_LOAD_DELAY
        cfg["timeout_page_load"] = DEFAULT_TIMEOUT_PAGE_LOAD
        cfg["timeout_table_visible"] = DEFAULT_TIMEOUT_TABLE_VISIBLE
        cfg["timeout_row_visible"] = DEFAULT_TIMEOUT_ROW_VISIBLE
        cfg["timeout_cell_text"] = DEFAULT_TIMEOUT_CELL_TEXT
        cfg["timeout_element_attribute"] = DEFAULT_TIMEOUT_ELEMENT_ATTRIBUTE
        cfg["page_load_strategy"] = DEFAULT_PAGE_LOAD_STRATEGY

    return cfg


# download 默认值
DEFAULT_DOWNLOAD_BASE_URL = "https://www.chictr.org.cn/showproj.html"
DEFAULT_DOWNLOAD_MAX_WORKERS = 10
DEFAULT_DOWNLOAD_PAGE_SIZE = 10
DEFAULT_TIMEOUT_PAGE_LOAD_DOWNLOAD = 30000


def load_download_config(
    config: configparser.ConfigParser,
    config_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """从 config 加载 download 相关配置（[download]、[database]、[browser]）。"""
    base = config_path.parent if config_path else Path.cwd()
    cfg: Dict[str, Any] = {}

    if config.has_section("download"):
        cfg["base_url"] = config.get("download", "base_url", fallback=DEFAULT_DOWNLOAD_BASE_URL)
        cfg["max_workers"] = config.getint("download", "max_workers", fallback=DEFAULT_DOWNLOAD_MAX_WORKERS)
        raw = config.get("download", "download_path", fallback="").strip()
        if raw:
            p = Path(raw)
            cfg["download_path"] = p.resolve() if p.is_absolute() else (base / raw).resolve()
        else:
            cfg["download_path"] = Path("")
        cfg["page_size"] = config.getint("download", "page_size", fallback=DEFAULT_DOWNLOAD_PAGE_SIZE)
        cfg["db_batch_enabled"] = config.getboolean("download", "db_batch_enabled", fallback=True)
        cfg["page_load_strategy"] = config.get("download", "page_load_strategy", fallback="networkidle")
        cfg["timeout_page_load_download"] = config.getint(
            "download", "timeout_page_load_download", fallback=DEFAULT_TIMEOUT_PAGE_LOAD_DOWNLOAD
        )
    else:
        cfg["base_url"] = DEFAULT_DOWNLOAD_BASE_URL
        cfg["max_workers"] = DEFAULT_DOWNLOAD_MAX_WORKERS
        cfg["download_path"] = Path("")
        cfg["page_size"] = DEFAULT_DOWNLOAD_PAGE_SIZE
        cfg["db_batch_enabled"] = True
        cfg["page_load_strategy"] = "networkidle"
        cfg["timeout_page_load_download"] = DEFAULT_TIMEOUT_PAGE_LOAD_DOWNLOAD

    if config.has_section("database"):
        raw = config.get("database", "database_path", fallback="").strip()
        if raw:
            p = Path(raw)
            cfg["database_path"] = p.resolve() if p.is_absolute() else (base / raw).resolve()
        else:
            cfg["database_path"] = Path("")
        cfg["use_wal_mode"] = config.getboolean("database", "use_wal_mode", fallback=True)
        cfg["create_if_not_exists"] = config.getboolean("database", "create_if_not_exists", fallback=True)
        cfg["busy_timeout_ms"] = config.getint("database", "busy_timeout_ms", fallback=30000)
    else:
        cfg["database_path"] = Path("")
        cfg["use_wal_mode"] = True
        cfg["create_if_not_exists"] = True
        cfg["busy_timeout_ms"] = 30000

    if config.has_section("browser"):
        cfg["headless"] = config.getboolean("browser", "headless", fallback=True)
        cfg["slow_mo"] = config.getint("browser", "slow_mo", fallback=0)
        cfg["viewport_width"] = config.getint("browser", "viewport_width", fallback=1920)
        cfg["viewport_height"] = config.getint("browser", "viewport_height", fallback=1080)
        ua = config.get("browser", "user_agent", fallback="").strip()
        cfg["user_agent"] = ua or ""
        cfg["locale"] = config.get("browser", "locale", fallback="zh-CN")
        cfg["timezone"] = config.get("browser", "timezone", fallback="Asia/Shanghai")
        perm = config.get("browser", "permissions", fallback="").strip()
        cfg["permissions"] = [p.strip() for p in perm.split(",") if p.strip()] if perm else []
    else:
        cfg["headless"] = True
        cfg["slow_mo"] = 0
        cfg["viewport_width"] = 1920
        cfg["viewport_height"] = 1080
        cfg["user_agent"] = ""
        cfg["locale"] = "zh-CN"
        cfg["timezone"] = "Asia/Shanghai"
        cfg["permissions"] = []

    return cfg


def load_parser_config(
    config: configparser.ConfigParser,
    config_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """从 config 加载 parser 相关配置（[parser] 及 [database]）。"""
    base = config_path.parent if config_path else Path.cwd()

    db_path = config.get("database", "database_path", fallback="").strip()
    database_path = (base / db_path).resolve() if db_path else Path("")
    create_if_not_exists = config.getboolean("database", "create_if_not_exists", fallback=True)
    use_wal_mode = config.getboolean("database", "use_wal_mode", fallback=True)

    parser_dir_raw = config.get("parser", "parser_dir", fallback="").strip()
    parser_dir = (base / parser_dir_raw).resolve() if parser_dir_raw else Path("")
    delete_source_file = config.getboolean("parser", "delete_source_file", fallback=False)
    save_path_raw = config.get("parser", "save_path", fallback="").strip()
    save_path = (base / save_path_raw).resolve() if save_path_raw else None
    max_workers_raw = config.get("parser", "max_workers", fallback="").strip()
    max_workers = config.getint("parser", "max_workers") if max_workers_raw else None

    return {
        "parser_dir": parser_dir,
        "database_path": database_path,
        "create_if_not_exists": create_if_not_exists,
        "use_wal_mode": use_wal_mode,
        "delete_source_file": delete_source_file,
        "save_path": save_path,
        "max_workers": max_workers,
    }
