"""CDE 突破性治疗品种公示列表页：分页、getBreakthroughCureList 与行双击 getBreakthroughInfo。

与 ``tests/cde/8_breakthrough/test_open_breakthrough_list.py`` 一致；无 tab 面板时回退到 ``content`` 根节点。
"""

import logging
from typing import Any

from playwright.sync_api import Locator, Page, sync_playwright

from apps.cde.utils.page_accept import content_id_from_url
from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page

GET_BREAKTHROUGH_CURE_LIST_API = "**/main/breakthrough/getBreakthroughCureList*"
GET_BREAKTHROUGH_INFO_API = "**/main/breakthrough/getBreakthroughInfo*"


def breakthrough_active_panel(content: Locator) -> Locator:
    """获取当前展示的内容面板（含分页条）；无 ``layui-show`` 子项时退回 ``content``。

    Args:
        content: 列表页 ``content_*`` 根定位器。

    Returns:
        当前可见面板或 ``content`` 自身。
    """
    panel = content.locator(".layui-tab-content > .layui-tab-item.layui-show")
    if panel.count() == 0:
        return content
    panel.wait_for(state="attached", timeout=10000)
    return panel


def _parse_list_payload(data: dict[str, Any]) -> tuple[int, int, list[dict[str, Any]]]:
    """从 getBreakthroughCureList 顶层 JSON 解析总页数、总条数与 records。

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


def fill_breakthrough_page_input(content: Locator, value: str, *, logger: logging.Logger) -> None:
    """在突破性治疗列表当前面板的分页区填写页码。

    Args:
        content: 列表页 ``content_*`` 根定位器。
        value: 页码字符串。
        logger: 日志器。
    """
    panel = breakthrough_active_panel(content)
    input_el = panel.locator(".layui-laypage-skip .layui-input")
    input_el.wait_for(state="attached", timeout=10000)
    input_el.fill(value)
    logger.debug("  已填写突破性治疗分页页码: {}", value)


def click_breakthrough_laypage_confirm(
    content: Locator,
    page: Page,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """点击分页确定并监听 getBreakthroughCureList，返回 JSON。

    Args:
        content: 列表页 content 根定位器。
        page: Playwright 页面对象。
        timeout_ms: 等待接口超时（毫秒）。
        logger: 日志器。

    Returns:
        接口 JSON 对象。
    """
    panel = breakthrough_active_panel(content)
    btn_el = panel.locator(".layui-laypage-skip .layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response(GET_BREAKTHROUGH_CURE_LIST_API, timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    logger.debug("  已点击突破性治疗分页确认按钮")
    response = response_info.value
    data = response.json()
    logger.debug("  getBreakthroughCureList 完成 HTTP={}", response.status)
    return data if isinstance(data, dict) else {}


def set_breakthrough_laypage_limits_per_page(
    content: Locator,
    page: Page,
    per_page: str,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """在当前内容面板分页区内将「条/页」下拉改为指定 value，并等待 getBreakthroughCureList。

    Args:
        content: 列表页 ``content_*`` 根定位器。
        page: Playwright Page。
        per_page: ``select`` 的 value，如 ``"50"`` 表示 50 条/页。
        timeout_ms: 等待接口超时（毫秒）。
        logger: 日志器。

    Returns:
        getBreakthroughCureList 响应 JSON（dict；非 dict 时返回空 dict）。
    """
    panel = breakthrough_active_panel(content)
    limits_select = panel.locator(".layui-laypage-limits select")
    limits_select.wait_for(state="attached", timeout=120000)
    with page.expect_response(GET_BREAKTHROUGH_CURE_LIST_API, timeout=timeout_ms) as response_info:
        limits_select.select_option(value=per_page)
    logger.info("  已设置突破性治疗每页条数 value={}", per_page)
    response = response_info.value
    data = response.json()
    logger.debug("  getBreakthroughCureList（每页条数）HTTP={}", response.status)
    return data if isinstance(data, dict) else {}


def close_breakthrough_detail_layers(page: Page) -> None:
    """关闭详情弹层，避免遮挡下一行双击。

    Args:
        page: Playwright 页面对象。
    """
    close_buttons = page.locator(".layui-layer-close")
    for index in range(close_buttons.count() - 1, -1, -1):
        button = close_buttons.nth(index)
        if button.is_visible():
            button.click(force=True)
            page.wait_for_timeout(200)


def collect_breakthrough_merged_records(
    content: Locator,
    page: Page,
    list_records: list[dict[str, Any]],
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> list[dict[str, Any]]:
    """按列表顺序双击行，监听 getBreakthroughInfo，与 ``list_records`` 合并为写库用字典列表。

    行为与 ``tests/cde/8_breakthrough/test_open_breakthrough_list.py`` 中分页后对 ``tbody tr[ondblclick]``
    的双击与关层一致。

    Args:
        content: 列表页 ``content_*`` 根定位器。
        page: Playwright 页面对象。
        list_records: 当前页 ``getBreakthroughCureList`` 的 ``records``。
        timeout_ms: 等待详情接口超时（毫秒）。
        logger: 日志器。

    Returns:
        每条为 ``{**list_item, **detail_data}``；``list_records`` 为空时返回空列表。

    Raises:
        RuntimeError: 有列表数据但页面上没有可双击行时。
    """
    if not list_records:
        return []

    panel = breakthrough_active_panel(content)
    rows = panel.locator("tbody tr[ondblclick]")
    page.wait_for_timeout(500)
    row_count = rows.count()
    if row_count == 0:
        raise RuntimeError("突破性治疗列表未找到可双击行 (tbody tr[ondblclick])")

    if row_count != len(list_records):
        logger.warning(
            "  可双击行数 {} 与接口 records 条数 {} 不一致，按较小值处理",
            row_count,
            len(list_records),
        )

    n = min(row_count, len(list_records))
    merged: list[dict[str, Any]] = []
    for index in range(n):
        row = rows.nth(index)
        row.scroll_into_view_if_needed(timeout=10000)
        list_item = list_records[index]
        with page.expect_response(GET_BREAKTHROUGH_INFO_API, timeout=timeout_ms) as response_info:
            row.dblclick(force=True)
        detail_body = response_info.value.json()
        detail_dict = detail_body if isinstance(detail_body, dict) else {}
        inner = detail_dict.get("data")
        detail_data = inner if isinstance(inner, dict) else {}
        merged.append({**list_item, **detail_data})
        close_breakthrough_detail_layers(page)
        logger.debug("  突破性治疗第 {}/{} 行详情已合并", index + 1, n)

    return merged


def get_breakthrough_pagination_meta(
    browser_config: BrowserConfig,
    target_url: str,
    *,
    logger: logging.Logger,
) -> tuple[int, int]:
    """打开突破性治疗列表页，将每页条数设为 50 后从 getBreakthroughCureList 响应解析总页数与总条数。

    Args:
        browser_config: 浏览器配置。
        target_url: 列表页 URL。
        logger: 日志器。

    Returns:
        ``(pages, total)``；失败时返回 ``(0, 0)``。
    """
    url = (target_url or "").strip()
    if not url:
        logger.warning("  target_url 为空，无法获取突破性治疗分页信息")
        return 0, 0

    content_id = content_id_from_url(url)
    if not content_id:
        logger.warning("  无法从 URL 解析 content_id: {}", url)
        return 0, 0
    logger.debug("  content_id={}", content_id)

    timeout_ms = int(getattr(browser_config, "page_timeout", 60000) or 60000)
    logger.info("  获取突破性治疗分页信息: url={} timeout_ms={}", url, timeout_ms)

    try:
        with sync_playwright() as playwright:
            browser = create_browser(playwright, browser_config)
            context = create_browser_context(browser, browser_config)
            page = create_browser_page(context)
            try:
                logger.info("  正在打开突破性治疗列表页...")
                page.goto(url, timeout=timeout_ms)
                content = page.locator(f"#{content_id}")
                content.wait_for(state="attached", timeout=10000)
                body_dict = set_breakthrough_laypage_limits_per_page(
                    content,
                    page,
                    "50",
                    timeout_ms=timeout_ms,
                    logger=logger,
                )
                pages, total, _ = _parse_list_payload(body_dict)
                logger.info(
                    "  getBreakthroughCureList（50 条/页）pages={} total={}",
                    pages,
                    total,
                )
                return pages, total
            finally:
                context.close()
                browser.close()
    except Exception as exc:
        logger.exception(
            "  获取突破性治疗分页信息失败: {}",
            exc,
        )
        return 0, 0
