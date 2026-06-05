"""CDE 优先审评审批公示列表页：分页跳转与 getPriorityApprovalList 响应解析。

与 ``tests/cde/7_priority/test_open_priority_list.py`` 选择器一致：多 tab 下需先定位 ``layui-show`` 面板再操作分页条。
"""

import logging
from typing import Any

from playwright.sync_api import Locator, Page, sync_playwright

from apps.cde.utils.page_accept import content_id_from_url
from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page

GET_PRIORITY_APPROVAL_LIST_API = "**/main/priority/getPriorityApprovalList*"
GET_PRIORITY_APPROVAL_INFO_API = "**/main/priority/getPriorityApprovalInfo*"


def priority_active_panel(content: Locator) -> Locator:
    """获取当前展示的优先审评 tab 面板（含分页条）。

    Args:
        content: 列表页 ``content_*`` 根定位器。

    Returns:
        当前带 ``layui-show`` 的 tab 面板定位器。
    """
    panel = content.locator(".layui-tab-content > .layui-tab-item.layui-show")
    panel.wait_for(state="attached", timeout=10000)
    return panel


def _parse_list_payload(data: dict[str, Any]) -> tuple[int, int, list[dict[str, Any]]]:
    """从 getPriorityApprovalList 顶层 JSON 解析总页数、总条数与 records。

    Args:
        data: 接口响应 ``response.json()``。

    Returns:
        ``(pages, total, records)``；解析失败时返回 ``(0, 0, [])``。
    """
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


def priority_list_records(data: dict[str, Any]) -> list[dict[str, Any]]:
    """从 getPriorityApprovalList 顶层 JSON 取出 ``records`` 列表."""
    _, _, records = _parse_list_payload(data)
    return records


def close_priority_detail_layers(page: Page) -> None:
    """关闭优先审评详情弹层, 避免遮挡下一行双击.

    与 ``tests/cde/7_priority/test_open_priority_list.py`` 中 ``close_open_layers`` 一致.
    """
    close_buttons = page.locator(".layui-layer-close")
    for index in range(close_buttons.count() - 1, -1, -1):
        button = close_buttons.nth(index)
        if button.is_visible():
            button.click(force=True)
            page.wait_for_timeout(200)


def fetch_priority_detail_responses_for_page(
    content: Locator,
    page: Page,
    records: list[dict[str, Any]],
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> list[dict[str, Any]]:
    """按列表顺序双击行, 监听 getPriorityApprovalInfo, 返回每条详情接口顶层 JSON.

    列表与详情的字段组合由调用方 (如 worker ``task``) 完成, 本函数不依赖 ``database`` 包.

    选择器与 ``tests/cde/7_priority/test_open_priority_list.py`` 一致:
    当前 ``layui-show`` 面板内 ``tbody tr[ondblclick*='openPriorityReviewDetail']``.

    Args:
        content: 列表页 ``content_*`` 根定位器.
        page: Playwright 页面对象.
        records: 本页 ``getPriorityApprovalList`` 解析得到的 ``records`` (用于确定双击次数上界).
        timeout_ms: 单次详情接口等待超时 (毫秒).
        logger: 日志器.

    Returns:
        与成功双击次数一致的详情 ``response.json()`` 列表, 与 ``records`` 前 ``n`` 条按索引一一对应;
        行数不足时仅处理前 ``min(rows, len(records))`` 条.
    """
    if not records:
        return []

    panel = priority_active_panel(content)
    rows = panel.locator("tbody tr[ondblclick*='openPriorityReviewDetail']")
    page.wait_for_timeout(500)
    row_count = rows.count()
    n = min(row_count, len(records))
    if n < len(records):
        logger.warning(
            "  可双击行数 {} 小于本页 records 条数 {}, 仅拉取前 {} 条详情",
            row_count,
            len(records),
            n,
        )
    if n == 0:
        logger.warning("  当前页无可双击行, 本页无详情响应")
        return []

    payloads: list[dict[str, Any]] = []
    for i in range(n):
        row = rows.nth(i)
        row.scroll_into_view_if_needed(timeout=10000)
        with page.expect_response(GET_PRIORITY_APPROVAL_INFO_API, timeout=timeout_ms) as info:
            row.dblclick(force=True)
        response = info.value
        payload = response.json()
        if not isinstance(payload, dict):
            payload = {}
        payloads.append(payload)
        close_priority_detail_layers(page)

    return payloads


def fill_priority_page_input(content: Locator, value: str, *, logger: logging.Logger) -> None:
    """在优先审评列表当前 tab 的分页区填写页码。

    Args:
        content: 列表页 ``content_*`` 根定位器。
        value: 页码字符串。
        logger: 日志器。
    """
    panel = priority_active_panel(content)
    input_el = panel.locator(".layui-laypage-skip .layui-input")
    input_el.wait_for(state="attached", timeout=10000)
    input_el.fill(value)
    logger.debug("  已填写优先审评分页页码: {}", value)


def click_priority_laypage_confirm(
    content: Locator,
    page: Page,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """点击分页确定并监听 getPriorityApprovalList，返回 JSON。

    Args:
        content: 列表页 content 根定位器。
        page: Playwright 页面对象。
        timeout_ms: 等待接口超时（毫秒）。
        logger: 日志器。

    Returns:
        接口 JSON 对象。
    """
    panel = priority_active_panel(content)
    btn_el = panel.locator(".layui-laypage-skip .layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response(GET_PRIORITY_APPROVAL_LIST_API, timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    logger.debug("  已点击优先审评分页确认按钮")
    response = response_info.value
    data = response.json()
    logger.debug("  getPriorityApprovalList 完成 HTTP={}", response.status)
    return data if isinstance(data, dict) else {}


def set_priority_laypage_limits_per_page(
    content: Locator,
    page: Page,
    per_page: str,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """在当前展示的优先审评 tab 分页区内将「条/页」下拉改为指定 value，并等待 getPriorityApprovalList。

    Args:
        content: 列表页 ``content_*`` 根定位器。
        page: Playwright Page。
        per_page: ``select`` 的 value，如 ``"50"`` 表示 50 条/页。
        timeout_ms: 等待接口超时（毫秒）。
        logger: 日志器。

    Returns:
        getPriorityApprovalList 响应 JSON（dict；非 dict 时返回空 dict）。
    """
    panel = priority_active_panel(content)
    limits_select = panel.locator(".layui-laypage-limits select")
    limits_select.wait_for(state="attached", timeout=120000)
    with page.expect_response(GET_PRIORITY_APPROVAL_LIST_API, timeout=timeout_ms) as response_info:
        limits_select.select_option(value=per_page)
    logger.info("  已设置优先审评每页条数 value={}", per_page)
    response = response_info.value
    data = response.json()
    logger.debug("  getPriorityApprovalList（每页条数）HTTP={}", response.status)
    return data if isinstance(data, dict) else {}


def get_priority_pagination_meta(
    browser_config: BrowserConfig,
    target_url: str,
    *,
    logger: logging.Logger,
) -> tuple[int, int]:
    """打开优先审评列表页，将每页条数设为 50 后从 getPriorityApprovalList 响应解析总页数与总条数。

    Args:
        browser_config: 浏览器配置。
        target_url: 优先审评列表页 URL。
        logger: 日志器。

    Returns:
        ``(pages, total)``；失败时返回 ``(0, 0)``。
    """
    url = (target_url or "").strip()
    if not url:
        logger.warning("  target_url 为空，无法获取优先审评分页信息")
        return 0, 0

    content_id = content_id_from_url(url)
    if not content_id:
        logger.warning("  无法从 URL 解析 content_id: {}", url)
        return 0, 0
    logger.debug("  content_id={}", content_id)

    timeout_ms = int(getattr(browser_config, "page_timeout", 60000) or 60000)
    logger.info("  获取优先审评分页信息: url={} timeout_ms={}", url, timeout_ms)

    try:
        with sync_playwright() as playwright:
            browser = create_browser(playwright, browser_config)
            context = create_browser_context(browser, browser_config)
            page = create_browser_page(context)
            try:
                logger.info("  正在打开优先审评列表页...")
                page.goto(url, timeout=timeout_ms)
                content = page.locator(f"#{content_id}")
                content.wait_for(state="attached", timeout=10000)
                body_dict = set_priority_laypage_limits_per_page(
                    content,
                    page,
                    "50",
                    timeout_ms=timeout_ms,
                    logger=logger,
                )
                pages, total, _ = _parse_list_payload(body_dict)
                logger.info(
                    "  getPriorityApprovalList（50 条/页）pages={} total={}",
                    pages,
                    total,
                )
                return pages, total
            finally:
                context.close()
                browser.close()
    except Exception as exc:
        logger.exception(
            "  获取优先审评分页信息失败: {}",
            exc,
        )
        return 0, 0
