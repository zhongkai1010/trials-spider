"""CDE 沟通交流任务公示列表页：分页跳转与 getCommunicationList 响应解析。"""

import json
import logging
from typing import Any

from playwright.sync_api import Locator, Page, sync_playwright

from apps.cde.utils.page_accept import content_id_from_url
from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page

GET_COMMUNICATION_LIST_API = "**/main/xxgk/getCommunicationList*"


def communication_list_records(body: Any) -> list[dict[str, Any]]:
    """从 getCommunicationList 的 ``response.json()`` 中解析记录列表。

    兼容：根为数组；``data`` 为数组；``data`` 为 JSON 字符串；``data.records`` / ``rows`` / ``list`` 等。
    """
    if isinstance(body, list):
        return [r for r in body if isinstance(r, dict)]
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except json.JSONDecodeError:
            return []
    if not isinstance(body, dict):
        return []
    inner = body.get("data")
    if isinstance(inner, str):
        try:
            inner = json.loads(inner)
        except json.JSONDecodeError:
            inner = None
    if isinstance(inner, list):
        return [r for r in inner if isinstance(r, dict)]
    if isinstance(inner, dict):
        for key in ("records", "rows", "list", "items"):
            raw = inner.get(key)
            if isinstance(raw, list):
                return [r for r in raw if isinstance(r, dict)]
    raw = body.get("records")
    if isinstance(raw, list):
        return [r for r in raw if isinstance(r, dict)]
    return []


def _parse_list_payload(data: dict[str, Any]) -> tuple[int, int, list[dict[str, Any]]]:
    """从 getCommunicationList 顶层 JSON 解析总页数、总条数与 records。

    Args:
        data: 接口响应 ``response.json()``。

    Returns:
        ``(pages, total, records)``；解析失败时返回 ``(0, 0, [])``。
    """
    if not isinstance(data, dict):
        return 0, 0, []
    inner = data.get("data")
    if isinstance(inner, str):
        try:
            inner = json.loads(inner)
        except json.JSONDecodeError:
            inner = None
    pages, total = 0, 0
    if isinstance(inner, dict):
        pages = int(inner.get("pages", 0) or 0)
        total = int(inner.get("total", 0) or 0)
    elif isinstance(inner, list):
        total = len(inner)
        pages = int(data.get("pages", 0) or 0)
    records = communication_list_records(data)
    return pages, total, records


def _normalize_communication_json(raw: Any) -> dict[str, Any]:
    """将 getCommunicationList 的 ``response.json()`` 规范为字典。"""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, list):
        return {"code": 200, "data": {"records": raw}}
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
            if isinstance(parsed, list):
                return {"code": 200, "data": {"records": parsed}}
        except json.JSONDecodeError:
            pass
    return {}


def fill_consultation_page_input(content: Locator, value: str, *, logger: logging.Logger) -> None:
    """在沟通交流列表分页区填写页码（与测试脚本选择器一致）。

    Args:
        content: 列表页 ``content_*`` 根定位器。
        value: 页码字符串。
        logger: 日志器。
    """
    input_el = content.locator(".layui-laypage-skip .layui-input")
    input_el.wait_for(state="attached", timeout=10000)
    input_el.fill(value)
    logger.debug("  已填写沟通交流分页页码: {}", value)


def click_consultation_laypage_confirm(
    content: Locator,
    page: Page,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """点击分页确定并监听 getCommunicationList，返回 JSON。

    Args:
        content: 列表页 content 根定位器。
        page: Playwright 页面对象。
        timeout_ms: 等待接口超时（毫秒）。
        logger: 日志器。

    Returns:
        接口 JSON 对象。
    """
    btn_el = content.locator(".layui-laypage-skip .layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response(GET_COMMUNICATION_LIST_API, timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    logger.debug("  已点击沟通交流分页确认按钮")
    response = response_info.value
    raw = response.json()
    logger.debug("  getCommunicationList 完成 HTTP={}", response.status)
    return _normalize_communication_json(raw)


def set_consultation_laypage_limits_per_page(
    content: Locator,
    page: Page,
    per_page: str,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """在沟通交流分页区内将「条/页」下拉改为指定 value，并等待 getCommunicationList 响应。

    Args:
        content: 列表页 ``content_*`` 根定位器。
        page: Playwright Page。
        per_page: ``select`` 的 value，如 ``"50"`` 表示 50 条/页。
        timeout_ms: 等待接口超时（毫秒）。
        logger: 日志器。

    Returns:
        getCommunicationList 响应 JSON（已规范为 dict）。
    """
    limits_select = content.locator(".layui-laypage-limits select")
    limits_select.wait_for(state="attached", timeout=120000)
    with page.expect_response(GET_COMMUNICATION_LIST_API, timeout=timeout_ms) as response_info:
        limits_select.select_option(value=per_page)
    logger.info("  已设置沟通交流每页条数 value={}", per_page)
    response = response_info.value
    raw = response.json()
    logger.debug("  getCommunicationList（每页条数）HTTP={}", response.status)
    return _normalize_communication_json(raw)


def get_consultation_pagination_meta(
    browser_config: BrowserConfig,
    target_url: str,
    *,
    logger: logging.Logger,
) -> tuple[int, int]:
    """打开沟通交流列表页，将每页条数设为 50 后从 getCommunicationList 响应解析总页数与总条数。

    Args:
        browser_config: 浏览器配置。
        target_url: 沟通交流列表页 URL。
        logger: 日志器。

    Returns:
        ``(pages, total)``；失败时返回 ``(0, 0)``。
    """
    url = (target_url or "").strip()
    if not url:
        logger.warning("  target_url 为空，无法获取沟通交流分页信息")
        return 0, 0

    content_id = content_id_from_url(url)
    if not content_id:
        logger.warning("  无法从 URL 解析 content_id: {}", url)
        return 0, 0
    logger.debug("  content_id={}", content_id)

    timeout_ms = int(getattr(browser_config, "page_timeout", 60000) or 60000)
    logger.info("  获取沟通交流分页信息: url={} timeout_ms={}", url, timeout_ms)

    try:
        with sync_playwright() as playwright:
            browser = create_browser(playwright, browser_config)
            context = create_browser_context(browser, browser_config)
            page = create_browser_page(context)
            try:
                logger.info("  正在打开沟通交流列表页...")
                page.goto(url, timeout=timeout_ms)
                content = page.locator(f"#{content_id}")
                content.wait_for(state="attached", timeout=10000)
                body_dict = set_consultation_laypage_limits_per_page(
                    content,
                    page,
                    "50",
                    timeout_ms=timeout_ms,
                    logger=logger,
                )
                pages, total, _ = _parse_list_payload(body_dict)
                logger.info(
                    "  getCommunicationList（50 条/页）pages={} total={}",
                    pages,
                    total,
                )
                return pages, total
            finally:
                context.close()
                browser.close()
    except Exception as exc:
        logger.exception(
            "  获取沟通交流分页信息失败: {}",
            exc,
        )
        return 0, 0


def get_consultation_total_pages(
    browser_config: BrowserConfig,
    target_url: str,
    *,
    logger: logging.Logger,
) -> int:
    """从首次 getCommunicationList 响应解析总页数（兼容旧调用）。"""
    pages, _total = get_consultation_pagination_meta(browser_config, target_url, logger=logger)
    return pages
