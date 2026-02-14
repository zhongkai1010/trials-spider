"""浏览器操作工具模块

提供 Playwright 浏览器和页面的创建、管理等功能，包括浏览器上下文创建、
页面初始化、标签页管理等工具函数。
- URL 格式验证
- 页码验证
- 安全 URL 构建（防止 URL 注入）
- 浏览器资源管理（创建、验证、清理）
- 浏览器错误处理
"""

from typing import Any, Dict, Tuple

from playwright.sync_api import Browser, BrowserContext, Page, Playwright
from playwright_stealth import Stealth

from common.browser import (
    ANTIDETECT_CDP_SCRIPT,
    ANTIDETECT_INIT_SCRIPT,
    DEFAULT_PAGE_HEADERS,
    BrowserConfig,
)


def create_browser(playwright: Playwright, browser_config: BrowserConfig) -> "Browser":
    """使用 BrowserConfig 创建浏览器实例。"""
    return playwright.chromium.launch(
        headless=browser_config.headless,
        slow_mo=browser_config.slow_mo,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--disable-setuid-sandbox",
        ],
    )


def create_browser_context(
    browser: "Browser",
    browser_config: BrowserConfig,
) -> BrowserContext:
    """基于 BrowserConfig 创建浏览器上下文（隐私模式）。"""
    context_options: Dict[str, Any] = {
        "viewport": {"width": browser_config.viewport_width, "height": browser_config.viewport_height},
        "user_agent": browser_config.user_agent,
        "locale": browser_config.locale,
        "timezone_id": browser_config.timezone,
        "permissions": browser_config.permissions,
        "java_script_enabled": True,
        "accept_downloads": True,
        "ignore_https_errors": browser_config.ignore_https_errors,
    }
    if browser_config.geolocation is not None:
        context_options["geolocation"] = browser_config.geolocation

    context = browser.new_context(**context_options)

    # CDP 注入（与 common.browser_asyn 一致）
    try:
        temp_page = context.new_page()
        cdp_session = getattr(temp_page.context, "_cdp_session", None)
        if cdp_session:
            cdp_session.send(
                "Page.addScriptToEvaluateOnNewDocument",
                {"source": ANTIDETECT_CDP_SCRIPT},
            )
        temp_page.close()
    except Exception:
        pass

    context.add_init_script(ANTIDETECT_INIT_SCRIPT)
    return context


_stealth_sync = Stealth()


def create_browser_page(context: BrowserContext) -> Page:
    """初始化浏览器页面。导航前应用 stealth, 再设置与 common.browser_asyn 相同的请求头。"""
    page = context.new_page()
    _stealth_sync.apply_stealth_sync(page)
    page.set_extra_http_headers(DEFAULT_PAGE_HEADERS)
    return page
