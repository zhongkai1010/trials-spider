from configparser import ConfigParser
from typing import Any, Dict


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
