"""基于 Mozilla Firefox 的浏览器操作工具模块 (Playwright 同步 API).

与 ``common.browser_sync`` 在上下文、init 脚本、stealth、请求头方面对齐;
``create_browser`` 使用 ``playwright.firefox.launch(...)``.
Firefox 无 Chromium CDP, ``create_browser_context`` 内 CDP 注入分支一般为空操作,
仍保留结构以便与 ``browser_sync`` / ``browser_edge_sync`` 一致.
"""

from typing import Any, Dict

from playwright.sync_api import Browser, BrowserContext, Page, Playwright
from playwright_stealth import Stealth

from common.browser import (
    ANTIDETECT_CDP_SCRIPT,
    ANTIDETECT_INIT_SCRIPT,
    DEFAULT_PAGE_HEADERS,
    BrowserConfig,
)


def create_browser(playwright: Playwright, browser_config: BrowserConfig) -> "Browser":
    """使用 BrowserConfig 创建 Firefox 浏览器实例."""
    return playwright.firefox.launch(
        headless=browser_config.headless,
        slow_mo=browser_config.slow_mo,
    )


def create_browser_context(
    browser: "Browser",
    browser_config: BrowserConfig,
) -> BrowserContext:
    """基于 BrowserConfig 创建浏览器上下文 (隐私模式). 与 ``browser_sync`` 字段一致."""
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

    # CDP 为 Chromium 能力; Firefox 下通常无 session, 与 browser_sync 同结构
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
    """初始化浏览器页面. 导航前应用 stealth, 再设置与 ``browser_sync`` 相同的请求头."""
    page = context.new_page()
    _stealth_sync.apply_stealth_sync(page)
    page.set_extra_http_headers(DEFAULT_PAGE_HEADERS)
    return page
