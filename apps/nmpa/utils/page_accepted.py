"""NMPA 受理品种目录页面解析与操作。

封装获取页面总数等逻辑，供 worker 1_accepted 使用。
公共函数在 page 模块。
"""

import logging
from typing import Optional

from playwright.sync_api import sync_playwright

from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page

from .page import (
    click_and_get_response_data,
    content_id_from_url,
    set_year_dropdown,
)


def search_and_get_response_data(
    content, page, timeout_ms: int = 600000, logger: Optional[logging.Logger] = None
) -> dict:
    """点击受理品种查询按钮，监听 getMenuListHc 请求返回，解析并返回响应 JSON。"""
    return click_and_get_response_data(
        content,
        page,
        button_selector='button.searchBtn[onclick*="getAcceptList"]',
        response_url_pattern="**/main/xxgk/getMenuListHc*",
        timeout_ms=timeout_ms,
        logger=logger,
    )


def get_accepted_total_count(
    browser_config: BrowserConfig,
    target_url: str,
    year_range: str,
    logger: Optional[logging.Logger] = None,
) -> int:
    """打开受理品种目录页面，设置年份并查询，从 API 响应 data.data.pages 解析总页数。

    Args:
        browser_config: 浏览器配置（含 headless、page_timeout 等）
        target_url: CDE 受理品种列表页 URL
        year_range: 年份筛选，如 "2026"、"2015及以前"，空或"全部"表示不筛选
        logger: 可选日志

    Returns:
        解析得到的总页数，失败返回 0
    """
    timeout_ms = getattr(browser_config, "page_timeout", 600000)
    if logger:
        logger.info(
            "  获取受理品种总页数: target_url=%s, year_range=%r, timeout_ms=%d",
            target_url,
            year_range,
            timeout_ms,
        )

    content_id = content_id_from_url(target_url)
    if not content_id:
        if logger:
            logger.warning("  无法从 target_url 解析 content_id: %s", target_url)
        return 0
    if logger:
        logger.info("  解析 content_id: %s", content_id)

    try:
        with sync_playwright() as playwright:
            if logger:
                logger.info("  创建浏览器实例 (headless=%s)", getattr(browser_config, "headless", True))
            browser = create_browser(playwright, browser_config)
            context = create_browser_context(browser, browser_config)
            page = create_browser_page(context)
            page.set_default_timeout(timeout_ms)

            if logger:
                logger.info("  加载页面: %s", target_url)
            page.goto(target_url, timeout=timeout_ms)
            page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
            page.wait_for_load_state("networkidle", timeout=timeout_ms)
            if logger:
                logger.info("  页面加载完成")

            content = page.locator(f"#{content_id}")
            content.wait_for(state="attached", timeout=10000)
            if logger:
                logger.info("  content 容器已就绪: #%s", content_id)

            year_val = str(year_range).strip() if year_range else "全部"
            if year_val:
                if logger:
                    logger.info("  设置年份筛选: %s", year_val)
                set_year_dropdown(content, year_val, logger)

            data = search_and_get_response_data(content, page, timeout_ms, logger)
            inner = data.get("data") or {}
            pages = int(inner.get("pages", 0) or 0)
            if logger:
                logger.info("  API 响应: pages=%d", pages)

            context.close()
            browser.close()
            if logger:
                logger.info("  获取受理品种总页数完成: %d", pages)
            return pages
    except Exception as e:
        if logger:
            logger.error("  获取受理品种总页数失败: %s", e, exc_info=True)
        return 0
