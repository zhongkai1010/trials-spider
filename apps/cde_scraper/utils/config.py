import configparser
from pathlib import Path
from typing import Dict, List, Optional, Tuple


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


def validate_config(config: configparser.ConfigParser) -> Tuple[bool, List[str]]:
    """
    验证配置项的有效性。

    检查关键配置项是否存在和合法，返回验证结果和错误信息列表。

    Args:
        config: ConfigParser 对象

    Returns:
        tuple: (是否有效, 错误信息列表)
    """
    errors = []

    # 验证 [task] 部分
    if config.has_section("task"):
        max_page = config.getint("task", "max_page", fallback=-1)
        if max_page <= 0:
            errors.append("[task] max_page 必须大于 0")

        save_dir_str = config.get("task", "save_dir", fallback="").strip()
        if not save_dir_str:
            errors.append("[task] save_dir 不能为空")
    else:
        errors.append("缺少必需的配置节 [task]")

    # 验证 [thread] 部分
    if config.has_section("thread"):
        max_workers = config.getint("thread", "max_workers", fallback=-1)
        if max_workers <= 0:
            errors.append("[thread] max_workers 必须大于 0")
        elif max_workers > 100:
            errors.append("[thread] max_workers 不建议超过 100，可能导致资源耗尽")
    else:
        errors.append("缺少必需的配置节 [thread]")

    # 验证 [browser] 部分
    if config.has_section("browser"):
        target_url = config.get("browser", "target_url", fallback="").strip()
        if not target_url:
            errors.append("[browser] target_url 不能为空")

        page_timeout = config.getint("browser", "page_timeout", fallback=-1)
        if page_timeout <= 0:
            errors.append("[browser] page_timeout 必须大于 0")

        viewport_width = config.getint("browser", "viewport_width", fallback=-1)
        if viewport_width <= 0:
            errors.append("[browser] viewport_width 必须大于 0")

        viewport_height = config.getint("browser", "viewport_height", fallback=-1)
        if viewport_height <= 0:
            errors.append("[browser] viewport_height 必须大于 0")

        slow_mo = config.getint("browser", "slow_mo", fallback=-1)
        if slow_mo < 0:
            errors.append("[browser] slow_mo 不能为负数")
    else:
        errors.append("缺少必需的配置节 [browser]")

    # 验证 [retry] 部分（可选，但有默认值）
    if config.has_section("retry"):
        max_retries = config.getint("retry", "max_retries", fallback=-1)
        if max_retries < 0:
            errors.append("[retry] max_retries 不能为负数")

        max_refresh_retries = config.getint("retry", "max_refresh_retries", fallback=-1)
        if max_refresh_retries < 0:
            errors.append("[retry] max_refresh_retries 不能为负数")

        filename_retry_limit = config.getint(
            "retry", "filename_retry_limit", fallback=-1
        )
        if filename_retry_limit < 0:
            errors.append("[retry] filename_retry_limit 不能为负数")

    return len(errors) == 0, errors


def build_config(
    config: configparser.ConfigParser, config_path: Optional[Path] = None
) -> Dict:
    """
    从配置文件中提取抓取任务相关配置。

    根据 config.ini 文件结构，从以下部分读取配置：
    - [task] - max_page, save_dir
    - [thread] - max_workers
    - [browser] - 所有浏览器相关配置
    - [retry] - 重试相关配置

    Args:
        config: ConfigParser 对象
        config_path: 配置文件路径（可选），用于解析相对路径

    Returns:
        dict: 抓取任务配置字典

    Raises:
        ValueError: 当配置验证失败时抛出，包含详细的错误信息
    """
    # 验证配置有效性
    is_valid, errors = validate_config(config)
    if not is_valid:
        error_msg = "配置验证失败：\n" + "\n".join(f"  - {error}" for error in errors)
        raise ValueError(error_msg)

    scraper_config = {}

    # 默认启用
    scraper_config["enabled"] = True

    # 从 [task] 部分读取任务配置
    if config.has_section("task"):
        scraper_config["max_page"] = config.getint("task", "max_page", fallback=1000)
        save_dir_str = config.get("task", "save_dir", fallback="").strip()
        if save_dir_str:
            # 将相对路径转换为绝对路径（相对于配置文件所在目录）
            if config_path:
                config_dir = config_path.parent
            else:
                config_dir = Path.cwd()
            save_dir = (config_dir / save_dir_str).resolve()
        else:
            save_dir = Path(".")
        scraper_config["save_dir"] = save_dir
    else:
        scraper_config["max_page"] = 1000
        scraper_config["save_dir"] = Path(".")

    # 从 [thread] 部分读取线程配置
    if config.has_section("thread"):
        scraper_config["max_workers"] = config.getint(
            "thread", "max_workers", fallback=5
        )
    else:
        scraper_config["max_workers"] = 5

    # 从 [browser] 部分读取浏览器配置
    if config.has_section("browser"):
        scraper_config["target_url"] = config.get("browser", "target_url", fallback="")
        scraper_config["headless"] = config.getboolean(
            "browser", "headless", fallback=True
        )
        scraper_config["slow_mo"] = config.getint("browser", "slow_mo", fallback=500)
        scraper_config["page_timeout"] = (
            config.getint("browser", "page_timeout", fallback=60) * 1000
        )  # 转换为毫秒
        scraper_config["viewport_width"] = config.getint(
            "browser", "viewport_width", fallback=1920
        )
        scraper_config["viewport_height"] = config.getint(
            "browser", "viewport_height", fallback=1080
        )
        scraper_config["locale"] = config.get("browser", "locale", fallback="zh-CN")
        scraper_config["timezone"] = config.get(
            "browser", "timezone", fallback="Asia/Shanghai"
        )
        permissions_str = config.get("browser", "permissions", fallback="").strip()
        scraper_config["permissions"] = (
            [p.strip() for p in permissions_str.split(",") if p.strip()]
            if permissions_str
            else ["geolocation"]
        )
    else:
        # 默认浏览器配置
        scraper_config["target_url"] = ""
        scraper_config["headless"] = True
        scraper_config["slow_mo"] = 500
        scraper_config["page_timeout"] = 60000
        scraper_config["viewport_width"] = 1920
        scraper_config["viewport_height"] = 1080
        scraper_config["locale"] = "zh-CN"
        scraper_config["timezone"] = "Asia/Shanghai"
        scraper_config["permissions"] = ["geolocation"]

    # 从 [retry] 部分读取重试配置
    if config.has_section("retry"):
        scraper_config["max_retries"] = config.getint(
            "retry", "max_retries", fallback=10
        )
        scraper_config["max_refresh_retries"] = config.getint(
            "retry", "max_refresh_retries", fallback=2
        )
        scraper_config["filename_retry_limit"] = config.getint(
            "retry", "filename_retry_limit", fallback=3
        )
    else:
        scraper_config["max_retries"] = 10
        scraper_config["max_refresh_retries"] = 2
        scraper_config["filename_retry_limit"] = 3

    return scraper_config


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
