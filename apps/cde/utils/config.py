from configparser import ConfigParser
from typing import Any, Dict

from .types import RetryPolicy, ScraperConfig


def _config_getint(config: ConfigParser, section: str, key: str, default: int) -> int:
    try:
        return config.getint(section, key, fallback=default)
    except Exception:
        return default


def _config_getfloat(
    config: ConfigParser, section: str, key: str, default: float
) -> float:
    try:
        return config.getfloat(section, key, fallback=default)
    except Exception:
        return default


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
    """从 ConfigParser 加载并合并抓取配置（浏览器、页面、线程、文件、重试、断路器、退避）。"""
    browser_config = extract_browser_config(config)
    url = config.get(
        "browser",
        "target_url",
        fallback="http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml",
    )
    thread_count = config.getint("thread", "thread_count", fallback=10)
    save_dir = config.get(
        "file", "save_dir", fallback="D:/projects/spider-trials/data/cde"
    )
    browser_pool_size = _config_getint(config, "browser", "browser_pool_size", 4)
    retry = RetryPolicy(
        network_max_retries=_config_getint(config, "retry", "network_max_retries", 4),
        page_load_max_retries=_config_getint(
            config, "retry", "page_load_max_retries", 2
        ),
        element_max_retries=_config_getint(config, "retry", "element_max_retries", 1),
        circuit_breaker_threshold=_config_getint(
            config, "circuit_breaker", "consecutive_failure_threshold", 5
        ),
        base_delay_sec=_config_getfloat(config, "backoff", "base_delay_sec", 1.0),
        max_delay_sec=_config_getfloat(config, "backoff", "max_delay_sec", 60.0),
    )
    return ScraperConfig(
        browser_config=browser_config,
        url=url,
        thread_count=thread_count,
        save_dir=save_dir,
        browser_pool_size=min(browser_pool_size, thread_count),
        retry_policy=retry,
    )
