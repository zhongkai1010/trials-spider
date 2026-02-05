"""ChiCTR 浏览器工具函数.

封装列表首页总页数解析逻辑, 供 scraper run 使用.
"""

import logging
import re
from configparser import ConfigParser

from playwright.sync_api import sync_playwright

from common.browser_sync import create_browser, create_browser_context, create_browser_page
from utils.types import ScraperConfig

# ChiCTR 列表页基础 URL (页码参数: ?page=1, ?page=2, ...)
LIST_BASE_URL = "https://www.chictr.org.cn/searchproj.html"

# 分页区域 "共 N 页" 的正则, 用于提取总页数
RE_TOTAL_PAGES = re.compile(r"共\s*(\d+)\s*页")


def fetch_chictr_total_pages(
    scraper_config: ScraperConfig,
    config: ConfigParser,
    logger: logging.Logger,
) -> int:
    """使用单独 sync_playwright 打开 ChiCTR 列表首页并解析总页数."""
    page_timeout = getattr(scraper_config, "page_timeout", 30000) or 30000

    with sync_playwright() as playwright:
        browser = create_browser(playwright, scraper_config)
        try:
            context = create_browser_context(browser, scraper_config)
            page = create_browser_page(context)
            page.goto(LIST_BASE_URL, wait_until="networkidle", timeout=page_timeout)

            try:
                # 分页信息在页底, 如 "首页 < 1 2 ... > 尾页 共 11627 页 每页10条"
                locator = page.get_by_text(RE_TOTAL_PAGES, exact=False)
                text = locator.first.inner_text()
                match = RE_TOTAL_PAGES.search(text)
                if match:
                    total_pages = max(1, int(match.group(1)))
            except Exception as e:
                logger.warning("  解析总页数失败: %s, 使用默认 1", e)
        finally:
            browser.close()

    return total_pages
