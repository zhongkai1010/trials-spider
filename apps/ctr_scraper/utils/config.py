import configparser
from pathlib import Path
from typing import List, Optional, TypedDict

# =============================================================================
# 默认配置值（集中管理）
# =============================================================================

# 任务配置默认值
DEFAULT_START_PAGE = 1
DEFAULT_END_PAGE = 10

# 线程配置默认值
DEFAULT_MAX_WORKERS = 5

# 数据库配置默认值
DEFAULT_USE_WAL_MODE = True
DEFAULT_DB_BATCH_ENABLED = True

# 浏览器配置默认值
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

# =============================================================================
# 类型定义
# =============================================================================


class ScraperConfig(TypedDict, total=False):
    """抓取任务配置字典类型定义。

    使用 TypedDict 提供类型安全，所有字段都是可选的（total=False），
    因为配置可能来自配置文件，某些字段可能缺失。
    """

    # 任务配置
    enabled: bool  # 是否启用
    start_page: int  # 起始页数
    end_page: int  # 结束页数

    # 线程配置
    max_workers: int  # 最大工作线程数

    # 数据库配置
    database_path: Path  # 数据库文件路径
    use_wal_mode: bool  # 是否启用 WAL 模式
    db_batch_enabled: bool  # 是否启用批量操作

    # 浏览器配置
    base_url: str  # 基础 URL
    headless: bool  # 是否无头模式
    slow_mo: int  # 慢速模式延迟（毫秒）
    viewport_width: int  # 视口宽度（像素）
    viewport_height: int  # 视口高度（像素）
    user_agent: str  # 用户代理字符串
    locale: str  # 语言环境
    timezone: str  # 时区
    permissions: List[str]  # 权限列表
    sleep_page_load_delay: float  # 页面加载延迟（秒）
    timeout_page_load: int  # 页面加载超时（毫秒）
    timeout_table_visible: int  # 表格可见超时（毫秒）
    timeout_row_visible: int  # 行可见超时（毫秒）
    timeout_cell_text: int  # 单元格文本超时（毫秒）
    timeout_element_attribute: int  # 元素属性超时（毫秒）
    page_load_strategy: str  # 页面加载策略


# =============================================================================
# 配置函数
# =============================================================================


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


def validate_scraper_config(
    config: configparser.ConfigParser,
) -> tuple[bool, List[str]]:
    """
    验证抓取任务配置的有效性。

    Args:
        config: ConfigParser 对象

    Returns:
        tuple[bool, List[str]]: (是否有效, 错误信息列表)
    """
    errors: List[str] = []

    # 验证 [task] 部分
    if config.has_section("task"):
        start_page = config.getint("task", "start_page", fallback=DEFAULT_START_PAGE)
        end_page = config.getint("task", "end_page", fallback=DEFAULT_END_PAGE)

        if start_page < 1:
            errors.append("[task] start_page 必须大于等于 1")
        if end_page < 1:
            errors.append("[task] end_page 必须大于等于 1")
        if start_page > end_page:
            errors.append("[task] start_page 不能大于 end_page")

    # 验证 [thread] 部分
    if config.has_section("thread"):
        max_workers = config.getint(
            "thread", "max_workers", fallback=DEFAULT_MAX_WORKERS
        )
        if max_workers < 1:
            errors.append("[thread] max_workers 必须大于等于 1")

    # 验证 [database] 部分
    # 布尔值验证由 getboolean 自动处理，无需额外验证

    # 验证 [browser] 部分
    if config.has_section("browser"):
        slow_mo = config.getint("browser", "slow_mo", fallback=DEFAULT_SLOW_MO)
        if slow_mo < 0:
            errors.append("[browser] slow_mo 不能为负数")

        viewport_width = config.getint(
            "browser", "viewport_width", fallback=DEFAULT_VIEWPORT_WIDTH
        )
        if viewport_width < 1:
            errors.append("[browser] viewport_width 必须大于 0")

        viewport_height = config.getint(
            "browser", "viewport_height", fallback=DEFAULT_VIEWPORT_HEIGHT
        )
        if viewport_height < 1:
            errors.append("[browser] viewport_height 必须大于 0")

        sleep_page_load_delay = config.getfloat(
            "browser", "sleep_page_load_delay", fallback=DEFAULT_SLEEP_PAGE_LOAD_DELAY
        )
        if sleep_page_load_delay < 0:
            errors.append("[browser] sleep_page_load_delay 不能为负数")

        timeout_page_load = config.getint(
            "browser", "timeout_page_load", fallback=DEFAULT_TIMEOUT_PAGE_LOAD
        )
        if timeout_page_load < 0:
            errors.append("[browser] timeout_page_load 不能为负数")

        timeout_table_visible = config.getint(
            "browser", "timeout_table_visible", fallback=DEFAULT_TIMEOUT_TABLE_VISIBLE
        )
        if timeout_table_visible < 0:
            errors.append("[browser] timeout_table_visible 不能为负数")

        timeout_row_visible = config.getint(
            "browser", "timeout_row_visible", fallback=DEFAULT_TIMEOUT_ROW_VISIBLE
        )
        if timeout_row_visible < 0:
            errors.append("[browser] timeout_row_visible 不能为负数")

        timeout_cell_text = config.getint(
            "browser", "timeout_cell_text", fallback=DEFAULT_TIMEOUT_CELL_TEXT
        )
        if timeout_cell_text < 0:
            errors.append("[browser] timeout_cell_text 不能为负数")

        timeout_element_attribute = config.getint(
            "browser",
            "timeout_element_attribute",
            fallback=DEFAULT_TIMEOUT_ELEMENT_ATTRIBUTE,
        )
        if timeout_element_attribute < 0:
            errors.append("[browser] timeout_element_attribute 不能为负数")

    return len(errors) == 0, errors


def build_config(
    config: configparser.ConfigParser, config_path: Optional[Path] = None
) -> ScraperConfig:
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
        ScraperConfig: 抓取任务配置字典

    Raises:
        ValueError: 当配置验证失败时抛出，包含详细的错误信息
    """
    # 验证配置有效性
    is_valid, errors = validate_scraper_config(config)
    if not is_valid:
        error_msg = "配置验证失败：\n" + "\n".join(f"  - {error}" for error in errors)
        raise ValueError(error_msg)

    scraper_config: ScraperConfig = {}

    # 默认启用
    scraper_config["enabled"] = True

    # 从 [task] 部分读取任务配置
    if config.has_section("task"):
        scraper_config["start_page"] = config.getint(
            "task", "start_page", fallback=DEFAULT_START_PAGE
        )
        scraper_config["end_page"] = config.getint(
            "task", "end_page", fallback=DEFAULT_END_PAGE
        )
    else:
        scraper_config["start_page"] = DEFAULT_START_PAGE
        scraper_config["end_page"] = DEFAULT_END_PAGE

    # 从 [thread] 部分读取线程配置
    if config.has_section("thread"):
        scraper_config["max_workers"] = config.getint(
            "thread", "max_workers", fallback=DEFAULT_MAX_WORKERS
        )
    else:
        scraper_config["max_workers"] = DEFAULT_MAX_WORKERS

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
            "database", "use_wal_mode", fallback=DEFAULT_USE_WAL_MODE
        )
        scraper_config["db_batch_enabled"] = config.getboolean(
            "database", "db_batch_enabled", fallback=DEFAULT_DB_BATCH_ENABLED
        )
    else:
        scraper_config["database_path"] = Path("")
        scraper_config["use_wal_mode"] = DEFAULT_USE_WAL_MODE
        scraper_config["db_batch_enabled"] = DEFAULT_DB_BATCH_ENABLED

    # 从 [browser] 部分读取浏览器配置
    if config.has_section("browser"):
        scraper_config["base_url"] = config.get("browser", "base_url", fallback="")
        scraper_config["headless"] = config.getboolean(
            "browser", "headless", fallback=DEFAULT_HEADLESS
        )
        scraper_config["slow_mo"] = config.getint(
            "browser", "slow_mo", fallback=DEFAULT_SLOW_MO
        )
        scraper_config["viewport_width"] = config.getint(
            "browser", "viewport_width", fallback=DEFAULT_VIEWPORT_WIDTH
        )
        scraper_config["viewport_height"] = config.getint(
            "browser", "viewport_height", fallback=DEFAULT_VIEWPORT_HEIGHT
        )
        user_agent = config.get("browser", "user_agent", fallback="").strip()
        scraper_config["user_agent"] = user_agent if user_agent else ""
        scraper_config["locale"] = config.get(
            "browser", "locale", fallback=DEFAULT_LOCALE
        )
        scraper_config["timezone"] = config.get(
            "browser", "timezone", fallback=DEFAULT_TIMEZONE
        )
        permissions_str = config.get("browser", "permissions", fallback="").strip()
        scraper_config["permissions"] = (
            [p.strip() for p in permissions_str.split(",") if p.strip()]
            if permissions_str
            else []
        )
        scraper_config["sleep_page_load_delay"] = config.getfloat(
            "browser", "sleep_page_load_delay", fallback=DEFAULT_SLEEP_PAGE_LOAD_DELAY
        )
        scraper_config["timeout_page_load"] = config.getint(
            "browser", "timeout_page_load", fallback=DEFAULT_TIMEOUT_PAGE_LOAD
        )
        scraper_config["timeout_table_visible"] = config.getint(
            "browser", "timeout_table_visible", fallback=DEFAULT_TIMEOUT_TABLE_VISIBLE
        )
        scraper_config["timeout_row_visible"] = config.getint(
            "browser", "timeout_row_visible", fallback=DEFAULT_TIMEOUT_ROW_VISIBLE
        )
        scraper_config["timeout_cell_text"] = config.getint(
            "browser", "timeout_cell_text", fallback=DEFAULT_TIMEOUT_CELL_TEXT
        )
        scraper_config["timeout_element_attribute"] = config.getint(
            "browser",
            "timeout_element_attribute",
            fallback=DEFAULT_TIMEOUT_ELEMENT_ATTRIBUTE,
        )
        scraper_config["page_load_strategy"] = config.get(
            "browser", "page_load_strategy", fallback=DEFAULT_PAGE_LOAD_STRATEGY
        )
    else:
        # 默认浏览器配置
        scraper_config["base_url"] = ""
        scraper_config["headless"] = DEFAULT_HEADLESS
        scraper_config["slow_mo"] = DEFAULT_SLOW_MO
        scraper_config["viewport_width"] = DEFAULT_VIEWPORT_WIDTH
        scraper_config["viewport_height"] = DEFAULT_VIEWPORT_HEIGHT
        scraper_config["user_agent"] = ""
        scraper_config["locale"] = DEFAULT_LOCALE
        scraper_config["timezone"] = DEFAULT_TIMEZONE
        scraper_config["permissions"] = []
        scraper_config["sleep_page_load_delay"] = DEFAULT_SLEEP_PAGE_LOAD_DELAY
        scraper_config["timeout_page_load"] = DEFAULT_TIMEOUT_PAGE_LOAD
        scraper_config["timeout_table_visible"] = DEFAULT_TIMEOUT_TABLE_VISIBLE
        scraper_config["timeout_row_visible"] = DEFAULT_TIMEOUT_ROW_VISIBLE
        scraper_config["timeout_cell_text"] = DEFAULT_TIMEOUT_CELL_TEXT
        scraper_config["timeout_element_attribute"] = DEFAULT_TIMEOUT_ELEMENT_ATTRIBUTE
        scraper_config["page_load_strategy"] = DEFAULT_PAGE_LOAD_STRATEGY

    return scraper_config
