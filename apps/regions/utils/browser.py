"""Regions 浏览器操作：打开 URL 并等待加载完成.

提供出口函数，供 workers/1_xzqh_mca 等调用。调用方负责 with sync_playwright() 及用完后关闭 context、browser。
"""

import logging
from typing import Tuple

from playwright.sync_api import Browser, BrowserContext, Page, Playwright

from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page


def open_url_and_get_page(
    playwright: Playwright,
    web_url: str,
    browser_config: BrowserConfig,
    logger: logging.Logger,
) -> Tuple[Browser, BrowserContext, Page]:
    """使用 browser_sync 打开 web_url，等待页面加载完成后返回 (browser, context, page)。

    调用方需先 with sync_playwright() as playwright，传入 playwright；用完后关闭 context 与 browser。
    """
    page_timeout_ms = getattr(browser_config, "page_timeout", 60000) or 60000
    browser = create_browser(playwright, browser_config)
    context = create_browser_context(browser, browser_config)
    page = create_browser_page(context)
    page.goto(web_url, timeout=page_timeout_ms)
    page.wait_for_load_state("domcontentloaded", timeout=page_timeout_ms)
    page.wait_for_load_state("networkidle", timeout=page_timeout_ms)
    logger.info("  页面加载完成")
    return (browser, context, page)
