"""CDE 附条件批准品种公示列表页：分页与 getFtjpzqdList 响应解析。

与 ``tests/cde/16_conditional/test_open_conditional_list.py`` 一致：分页在 ``content_*`` 根下 ``.layui-laypage-skip``，
接口为 ``getFtjpzqdList``，``data`` 内 ``pages`` / ``total`` / ``records``。
"""

import logging
from typing import Any

from playwright.sync_api import Locator, Page, sync_playwright

from apps.cde.utils.page_accept import content_id_from_url
from apps.cde.utils.page_consultation import communication_list_records
from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page

GET_FTJPZQD_LIST_API = "**/main/xxgk/getFtjpzqdList*"


def _parse_conditional_list_payload(data: dict[str, Any]) -> tuple[int, int, list[dict[str, Any]]]:
    """从 getFtjpzqdList 顶层 JSON 解析总页数、总条数与 records。

    Args:
        data: 接口 ``response.json()`` 字典。

    Returns:
        ``(pages, total, records)``；解析失败时 ``records`` 为空列表。
    """
    if not isinstance(data, dict):
        return 0, 0, []
    inner = data.get("data")
    if not isinstance(inner, dict):
        inner = {}
    pages = int(inner.get("pages", 0) or 0)
    total = int(inner.get("total", 0) or 0)
    records = communication_list_records(data)
    return pages, total, records


def fill_conditional_page_input(content: Locator, value: str, *, logger: logging.Logger) -> None:
    """在附条件批准品种公示列表分页区填写页码。

    Args:
        content: 列表页 ``content_*`` 根定位器。
        value: 页码字符串。
        logger: 日志器。
    """
    input_el = content.locator(".layui-laypage-skip .layui-input")
    input_el.wait_for(state="attached", timeout=10000)
    input_el.fill(value)
    logger.debug("  已填写附条件批准品种分页页码: {}", value)


def click_conditional_laypage_confirm(
    content: Locator,
    page: Page,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """点击分页确定并监听 getFtjpzqdList，返回 JSON。

    Args:
        content: 列表页 content 根定位器。
        page: Playwright 页面对象。
        timeout_ms: 等待接口响应超时（毫秒）。
        logger: 日志器。

    Returns:
        接口 JSON 字典；非字典时返回空字典。
    """
    btn_el = content.locator(".layui-laypage-skip .layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response(GET_FTJPZQD_LIST_API, timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    logger.debug("  已点击附条件批准品种分页确认按钮")
    response = response_info.value
    body = response.json()
    logger.debug("  getFtjpzqdList 完成 HTTP={}", response.status)
    return body if isinstance(body, dict) else {}


def get_conditional_pagination_meta(
    browser_config: BrowserConfig,
    target_url: str,
    *,
    logger: logging.Logger,
) -> tuple[int, int]:
    """打开列表页，从首次 getFtjpzqdList 响应解析总页数与总条数。

    Args:
        browser_config: 浏览器配置（含 ``page_timeout``）。
        target_url: 附条件批准品种公示列表页 URL。
        logger: 日志器。

    Returns:
        ``(pages, total)``；失败时 ``(0, 0)``。
    """
    url = (target_url or "").strip()
    if not url:
        logger.warning("  target_url 为空，无法获取附条件批准品种分页信息")
        return 0, 0

    content_id = content_id_from_url(url)
    if not content_id:
        logger.warning("  无法从 URL 解析 content_id: {}", url)
        return 0, 0
    logger.debug("  content_id={}", content_id)

    timeout_ms = int(getattr(browser_config, "page_timeout", 60000) or 60000)
    logger.info("  获取附条件批准品种分页信息: url={} timeout_ms={}", url, timeout_ms)

    try:
        with sync_playwright() as playwright:
            browser = create_browser(playwright, browser_config)
            context = create_browser_context(browser, browser_config)
            page = create_browser_page(context)
            try:
                logger.info("  正在打开页面并监听 getFtjpzqdList 首次响应...")
                with page.expect_response(GET_FTJPZQD_LIST_API, timeout=timeout_ms) as first_info:
                    page.goto(url, timeout=timeout_ms)
                first = first_info.value
                body = first.json()
                body_dict = body if isinstance(body, dict) else {}
                pages, total, _ = _parse_conditional_list_payload(body_dict)
                logger.info(
                    "  首次 getFtjpzqdList HTTP={} pages={} total={}",
                    first.status,
                    pages,
                    total,
                )
                return pages, total
            finally:
                context.close()
                browser.close()
    except Exception as exc:
        logger.exception(
            "  获取附条件批准品种分页信息失败: {}",
            exc,
        )
        return 0, 0
