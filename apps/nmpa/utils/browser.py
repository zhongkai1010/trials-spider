"""NMPA 浏览器操作工具。

封装重启浏览器、关闭浏览器等逻辑，供 worker 1_accepted、2_review 等使用。
restart_browser 仅负责创建浏览器并打开 target_url，set_year_dropdown、search、
fill_page_input、click_laypage_confirm 由调用方在 task 中执行。
"""

from typing import Optional, Tuple

from playwright.sync_api import Browser, BrowserContext, Page, Playwright

from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page


def close_browser(
    browser: Optional[Browser] = None,
    context: Optional[BrowserContext] = None,
) -> None:
    """安全关闭 context 和 browser，忽略异常。"""
    try:
        if context:
            context.close()
    except Exception:
        pass
    try:
        if browser:
            browser.close()
    except Exception:
        pass


def restart_browser(
    playwright: Playwright,
    browser_config: BrowserConfig,
    target_url: str,
    timeout_ms: int = 60000,
) -> Tuple[Browser, BrowserContext, Page]:
    """创建新浏览器并打开 target_url，等待加载完成。仅负责重启，不执行 set_year_dropdown、search 等。

    Returns:
        (browser, context, page) 三元组
    """
    browser = create_browser(playwright, browser_config)
    context = create_browser_context(browser, browser_config)
    page = create_browser_page(context)
    page.set_default_timeout(timeout_ms)
    page.goto(target_url, timeout=timeout_ms)
    page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
    page.wait_for_load_state("networkidle", timeout=timeout_ms)
    return browser, context, page
