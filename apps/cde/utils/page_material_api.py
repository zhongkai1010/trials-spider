"""CDE 原辅包登记信息公示（原料药等）列表页：分页与 getYfbListHc 响应解析。

与 ``tests/cde/12_material_api/test_open_material_api_list.py`` 一致。
"""

import logging
from typing import Any

from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from playwright.sync_api import Locator, Page, sync_playwright
from utils.page_accept import content_id_from_url

GET_YFB_LIST_HC_API = "**/main/xxgk/getYfbListHc*"


def _parse_list_payload(data: dict[str, Any]) -> tuple[int, int, list[dict[str, Any]]]:
    """从 getYfbListHc 顶层 JSON 解析总页数、总条数与 records。"""
    if not isinstance(data, dict):
        return 0, 0, []
    inner = data.get("data")
    if not isinstance(inner, dict):
        inner = {}
    pages = int(inner.get("pages", 0) or 0)
    total = int(inner.get("total", 0) or 0)
    raw_records = inner.get("records")
    if not isinstance(raw_records, list):
        return pages, total, []
    records = [r for r in raw_records if isinstance(r, dict)]
    return pages, total, records


def fill_material_api_page_input(content: Locator, value: str, *, logger: logging.Logger) -> None:
    """在原辅包登记信息公示分页区填写页码。"""
    input_el = content.locator(".layui-laypage-skip .layui-input")
    input_el.wait_for(state="attached", timeout=10000)
    input_el.fill(value)
    logger.debug("  已填写原辅包登记分页页码: %s", value)


def click_material_api_laypage_confirm(
    content: Locator,
    page: Page,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """点击分页确定并监听 getYfbListHc，返回 JSON。"""
    btn_el = content.locator(".layui-laypage-skip .layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response(GET_YFB_LIST_HC_API, timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    logger.debug("  已点击原辅包登记分页确认按钮")
    response = response_info.value
    data = response.json()
    logger.debug("  getYfbListHc 完成 HTTP=%s", response.status)
    return data if isinstance(data, dict) else {}


def get_material_api_pagination_meta(
    browser_config: BrowserConfig,
    target_url: str,
    *,
    logger: logging.Logger,
) -> tuple[int, int]:
    """打开列表页，从首次 getYfbListHc 响应解析总页数与总条数。

    Returns:
        ``(pages, total)``；失败时返回 ``(0, 0)``。
    """
    url = (target_url or "").strip()
    if not url:
        logger.warning("  target_url 为空，无法获取原辅包登记分页信息")
        return 0, 0

    content_id = content_id_from_url(url)
    if not content_id:
        logger.warning("  无法从 URL 解析 content_id: %s", url)
        return 0, 0
    logger.debug("  content_id=%s", content_id)

    timeout_ms = int(getattr(browser_config, "page_timeout", 60000) or 60000)
    logger.info("  获取原辅包登记分页信息: url=%s timeout_ms=%d", url, timeout_ms)

    try:
        with sync_playwright() as playwright:
            browser = create_browser(playwright, browser_config)
            context = create_browser_context(browser, browser_config)
            page = create_browser_page(context)
            try:
                logger.info("  正在打开页面并监听 getYfbListHc 首次响应...")
                with page.expect_response(GET_YFB_LIST_HC_API, timeout=timeout_ms) as first_info:
                    page.goto(url, timeout=timeout_ms)
                first = first_info.value
                body = first.json()
                page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
                page.wait_for_load_state("networkidle", timeout=timeout_ms)
                body_dict = body if isinstance(body, dict) else {}
                pages, total, _ = _parse_list_payload(body_dict)
                logger.info(
                    "  首次 getYfbListHc HTTP=%s pages=%d total=%d",
                    first.status,
                    pages,
                    total,
                )
                return pages, total
            finally:
                context.close()
                browser.close()
    except Exception as exc:
        logger.error("  获取原辅包登记分页信息失败: %s", exc, exc_info=True)
        return 0, 0
