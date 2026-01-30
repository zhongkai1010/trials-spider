"""CTR 配置加载.

从 config.ini 读取各 worker 配置, 优先使用 common.constants 中的 section/key 常量.
"""

import configparser
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict

from common.constants import (
    BROWSER_SECTION,
    DATABASE_BUSY_TIMEOUT_MS,
    DATABASE_CREATE_IF_NOT_EXISTS,
    DATABASE_PATH,
    DATABASE_SECTION,
    DATABASE_USE_WAL_MODE,
    WORKER_DOWNLOAD_PATH,
    WORKER_NAME,
    WORKER_THREAD_COUNT,
)

# scraper 默认值
DEFAULT_START_PAGE = 1
DEFAULT_END_PAGE = 10
DEFAULT_THREAD_COUNT = 5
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
    """抓取任务配置."""

    name: str
    start_page: int
    end_page: int
    thread_count: int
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
    base = config_path.parent if config_path else Path.cwd()
    return (base / raw).resolve() if raw and str(raw).strip() else Path("")


def load_scraper_config(
    config: configparser.ConfigParser,
    config_path: Optional[Path] = None,
) -> ScraperConfig:
    """从 config 加载 scraper 相关配置([scraper], [database], [browser])."""
    cfg: ScraperConfig = {}
    scraper_section = "scraper"

    if config.has_section(scraper_section):
        cfg["name"] = config.get(scraper_section, WORKER_NAME, fallback="数据抓取")
        cfg["start_page"] = config.getint(scraper_section, "start_page", fallback=DEFAULT_START_PAGE)
        cfg["end_page"] = config.getint(scraper_section, "end_page", fallback=DEFAULT_END_PAGE)
        cfg["thread_count"] = config.getint(scraper_section, WORKER_THREAD_COUNT, fallback=DEFAULT_THREAD_COUNT)
    else:
        cfg["name"] = "数据抓取"
        cfg["start_page"] = DEFAULT_START_PAGE
        cfg["end_page"] = DEFAULT_END_PAGE
        cfg["thread_count"] = DEFAULT_THREAD_COUNT

    if config.has_section(DATABASE_SECTION):
        raw = config.get(DATABASE_SECTION, DATABASE_PATH, fallback="").strip()
        cfg["database_path"] = _resolve_path(config_path, raw) if raw else Path("")
        cfg["use_wal_mode"] = config.getboolean(DATABASE_SECTION, DATABASE_USE_WAL_MODE, fallback=DEFAULT_USE_WAL_MODE)
        cfg["create_if_not_exists"] = config.getboolean(DATABASE_SECTION, DATABASE_CREATE_IF_NOT_EXISTS, fallback=True)
        cfg["busy_timeout_ms"] = config.getint(DATABASE_SECTION, DATABASE_BUSY_TIMEOUT_MS, fallback=30000)
        cfg["db_batch_enabled"] = config.getboolean(
            DATABASE_SECTION, "db_batch_enabled", fallback=DEFAULT_DB_BATCH_ENABLED
        )
    else:
        cfg["database_path"] = Path("")
        cfg["use_wal_mode"] = DEFAULT_USE_WAL_MODE
        cfg["create_if_not_exists"] = True
        cfg["busy_timeout_ms"] = 30000
        cfg["db_batch_enabled"] = DEFAULT_DB_BATCH_ENABLED

    if config.has_section(BROWSER_SECTION):
        cfg["base_url"] = config.get(BROWSER_SECTION, "base_url", fallback="")
        cfg["headless"] = config.getboolean(BROWSER_SECTION, "headless", fallback=DEFAULT_HEADLESS)
        cfg["slow_mo"] = config.getint(BROWSER_SECTION, "slow_mo", fallback=DEFAULT_SLOW_MO)
        cfg["viewport_width"] = config.getint(BROWSER_SECTION, "viewport_width", fallback=DEFAULT_VIEWPORT_WIDTH)
        cfg["viewport_height"] = config.getint(BROWSER_SECTION, "viewport_height", fallback=DEFAULT_VIEWPORT_HEIGHT)
        ua = config.get(BROWSER_SECTION, "user_agent", fallback="").strip()
        cfg["user_agent"] = ua or ""
        cfg["locale"] = config.get(BROWSER_SECTION, "locale", fallback=DEFAULT_LOCALE)
        cfg["timezone"] = config.get(BROWSER_SECTION, "timezone", fallback=DEFAULT_TIMEZONE)
        perm = config.get(BROWSER_SECTION, "permissions", fallback="").strip()
        cfg["permissions"] = [p.strip() for p in perm.split(",") if p.strip()] if perm else []
        cfg["sleep_page_load_delay"] = config.getfloat(
            BROWSER_SECTION, "sleep_page_load_delay", fallback=DEFAULT_SLEEP_PAGE_LOAD_DELAY
        )
        cfg["timeout_page_load"] = config.getint(
            BROWSER_SECTION, "timeout_page_load", fallback=DEFAULT_TIMEOUT_PAGE_LOAD
        )
        cfg["timeout_table_visible"] = config.getint(
            BROWSER_SECTION, "timeout_table_visible", fallback=DEFAULT_TIMEOUT_TABLE_VISIBLE
        )
        cfg["timeout_row_visible"] = config.getint(
            BROWSER_SECTION, "timeout_row_visible", fallback=DEFAULT_TIMEOUT_ROW_VISIBLE
        )
        cfg["timeout_cell_text"] = config.getint(
            BROWSER_SECTION, "timeout_cell_text", fallback=DEFAULT_TIMEOUT_CELL_TEXT
        )
        cfg["timeout_element_attribute"] = config.getint(
            BROWSER_SECTION, "timeout_element_attribute", fallback=DEFAULT_TIMEOUT_ELEMENT_ATTRIBUTE
        )
        cfg["page_load_strategy"] = config.get(
            BROWSER_SECTION, "page_load_strategy", fallback=DEFAULT_PAGE_LOAD_STRATEGY
        )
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
DEFAULT_DOWNLOAD_THREAD_COUNT = 10
DEFAULT_DOWNLOAD_PAGE_SIZE = 10
DEFAULT_TIMEOUT_PAGE_LOAD_DOWNLOAD = 30000


def load_download_config(
    config: configparser.ConfigParser,
    config_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """从 config 加载 download 相关配置([download], [database], [browser])."""
    base = config_path.parent if config_path else Path.cwd()
    cfg: Dict[str, Any] = {}
    download_section = "download"

    if config.has_section(download_section):
        cfg["name"] = config.get(download_section, WORKER_NAME, fallback="页面下载")
        cfg["base_url"] = config.get(download_section, "base_url", fallback=DEFAULT_DOWNLOAD_BASE_URL)
        cfg["thread_count"] = config.getint(
            download_section, WORKER_THREAD_COUNT, fallback=DEFAULT_DOWNLOAD_THREAD_COUNT
        )
        raw = config.get(download_section, WORKER_DOWNLOAD_PATH, fallback="").strip()
        if raw:
            p = Path(raw)
            cfg["download_path"] = p.resolve() if p.is_absolute() else (base / raw).resolve()
        else:
            cfg["download_path"] = Path("")
        cfg["page_size"] = config.getint(download_section, "page_size", fallback=DEFAULT_DOWNLOAD_PAGE_SIZE)
        cfg["db_batch_enabled"] = config.getboolean(download_section, "db_batch_enabled", fallback=True)
        cfg["page_load_strategy"] = config.get(download_section, "page_load_strategy", fallback="networkidle")
        cfg["timeout_page_load_download"] = config.getint(
            download_section, "timeout_page_load_download", fallback=DEFAULT_TIMEOUT_PAGE_LOAD_DOWNLOAD
        )
    else:
        cfg["name"] = "页面下载"
        cfg["base_url"] = DEFAULT_DOWNLOAD_BASE_URL
        cfg["thread_count"] = DEFAULT_DOWNLOAD_THREAD_COUNT
        cfg["download_path"] = Path("")
        cfg["page_size"] = DEFAULT_DOWNLOAD_PAGE_SIZE
        cfg["db_batch_enabled"] = True
        cfg["page_load_strategy"] = "networkidle"
        cfg["timeout_page_load_download"] = DEFAULT_TIMEOUT_PAGE_LOAD_DOWNLOAD

    if config.has_section(DATABASE_SECTION):
        raw = config.get(DATABASE_SECTION, DATABASE_PATH, fallback="").strip()
        if raw:
            p = Path(raw)
            cfg["database_path"] = p.resolve() if p.is_absolute() else (base / raw).resolve()
        else:
            cfg["database_path"] = Path("")
        cfg["use_wal_mode"] = config.getboolean(DATABASE_SECTION, DATABASE_USE_WAL_MODE, fallback=True)
        cfg["create_if_not_exists"] = config.getboolean(DATABASE_SECTION, DATABASE_CREATE_IF_NOT_EXISTS, fallback=True)
        cfg["busy_timeout_ms"] = config.getint(DATABASE_SECTION, DATABASE_BUSY_TIMEOUT_MS, fallback=30000)
    else:
        cfg["database_path"] = Path("")
        cfg["use_wal_mode"] = True
        cfg["create_if_not_exists"] = True
        cfg["busy_timeout_ms"] = 30000

    if config.has_section(BROWSER_SECTION):
        cfg["headless"] = config.getboolean(BROWSER_SECTION, "headless", fallback=True)
        cfg["slow_mo"] = config.getint(BROWSER_SECTION, "slow_mo", fallback=0)
        cfg["viewport_width"] = config.getint(BROWSER_SECTION, "viewport_width", fallback=1920)
        cfg["viewport_height"] = config.getint(BROWSER_SECTION, "viewport_height", fallback=1080)
        ua = config.get(BROWSER_SECTION, "user_agent", fallback="").strip()
        cfg["user_agent"] = ua or ""
        cfg["locale"] = config.get(BROWSER_SECTION, "locale", fallback="zh-CN")
        cfg["timezone"] = config.get(BROWSER_SECTION, "timezone", fallback="Asia/Shanghai")
        perm = config.get(BROWSER_SECTION, "permissions", fallback="").strip()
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
    """从 config 加载 parser 相关配置([parser] 及 [database])."""
    base = config_path.parent if config_path else Path.cwd()
    parser_section = "parser"

    db_path = config.get(DATABASE_SECTION, DATABASE_PATH, fallback="").strip()
    database_path = (base / db_path).resolve() if db_path else Path("")
    create_if_not_exists = config.getboolean(DATABASE_SECTION, DATABASE_CREATE_IF_NOT_EXISTS, fallback=True)
    use_wal_mode = config.getboolean(DATABASE_SECTION, DATABASE_USE_WAL_MODE, fallback=True)

    parser_dir_raw = config.get(parser_section, "parser_dir", fallback="").strip()
    parser_dir = (base / parser_dir_raw).resolve() if parser_dir_raw else Path("")
    delete_source_file = config.getboolean(parser_section, "delete_source_file", fallback=False)
    save_path_raw = config.get(parser_section, "save_path", fallback="").strip()
    save_path = (base / save_path_raw).resolve() if save_path_raw else None
    thread_count_raw = config.get(parser_section, WORKER_THREAD_COUNT, fallback="").strip()
    thread_count = config.getint(parser_section, WORKER_THREAD_COUNT) if thread_count_raw else None

    return {
        "parser_dir": parser_dir,
        "database_path": database_path,
        "create_if_not_exists": create_if_not_exists,
        "use_wal_mode": use_wal_mode,
        "delete_source_file": delete_source_file,
        "save_path": save_path,
        "thread_count": thread_count,
    }
