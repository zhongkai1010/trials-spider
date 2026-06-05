"""CDE 原辅包公示页：药用辅料 tab 与 getYfbListHc 分页。

与 ``tests/cde/13_material_excipient/test_open_material_excipient_list.py`` 一致：
先切到「药用辅料登记数据」tab，分页在 ``.layui-tab-item.layui-show`` 面板内。
"""

import logging
from typing import Any

from playwright.sync_api import Locator, Page, sync_playwright

from apps.cde.utils.page_accept import content_id_from_url
from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page

GET_YFB_LIST_HC_API = "**/main/xxgk/getYfbListHc*"
MATERIAL_CERTIFICATE_EXCIPIENT_TAB = "药用辅料登记数据"


def material_certificate_active_panel(content: Locator) -> Locator:
    """当前展示的 tab 面板（含分页条）。"""
    panel = content.locator(".layui-tab-content > .layui-tab-item.layui-show")
    panel.wait_for(state="attached", timeout=10000)
    return panel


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


def switch_to_material_certificate_excipient_tab(
    content: Locator,
    page: Page,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """点击「药用辅料登记数据」tab，监听 getYfbListHc 并返回 JSON。"""
    tab_title = content.locator(".layui-tab-title")
    tab_title.wait_for(state="attached", timeout=10000)
    tab = tab_title.locator("li").filter(has_text=MATERIAL_CERTIFICATE_EXCIPIENT_TAB)
    tab.wait_for(state="visible", timeout=10000)
    with page.expect_response(GET_YFB_LIST_HC_API, timeout=timeout_ms) as response_info:
        tab.click(force=True)
    response = response_info.value
    body = response.json()
    logger.debug("  已切换药用辅料 tab HTTP={}", response.status)
    return body if isinstance(body, dict) else {}


def fill_material_certificate_page_input(content: Locator, value: str, *, logger: logging.Logger) -> None:
    """在当前 tab 面板分页区填写页码。"""
    panel = material_certificate_active_panel(content)
    input_el = panel.locator(".layui-laypage-skip .layui-input")
    input_el.wait_for(state="attached", timeout=10000)
    input_el.fill(value)
    logger.debug("  已填写药用辅料分页页码: {}", value)


def click_material_certificate_laypage_confirm(
    content: Locator,
    page: Page,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """点击分页确定并监听 getYfbListHc，返回 JSON。"""
    panel = material_certificate_active_panel(content)
    btn_el = panel.locator(".layui-laypage-skip .layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response(GET_YFB_LIST_HC_API, timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    logger.debug("  已点击药用辅料分页确认按钮")
    response = response_info.value
    data = response.json()
    logger.debug("  getYfbListHc 分页 HTTP={}", response.status)
    return data if isinstance(data, dict) else {}


def set_material_certificate_laypage_limits_per_page(
    content: Locator,
    page: Page,
    per_page: str,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """在当前药用辅料 tab 面板分页区内将「条/页」下拉改为指定 value，并等待 getYfbListHc。

    Args:
        content: 列表页 ``content_*`` 根定位器。
        page: Playwright Page。
        per_page: ``select`` 的 value，如 ``"50"`` 表示 50 条/页。
        timeout_ms: 等待接口超时（毫秒）。
        logger: 日志器。

    Returns:
        getYfbListHc 响应 JSON（dict；非 dict 时返回空 dict）。
    """
    panel = material_certificate_active_panel(content)
    limits_select = panel.locator(".layui-laypage-limits select")
    limits_select.wait_for(state="attached", timeout=120000)
    with page.expect_response(GET_YFB_LIST_HC_API, timeout=timeout_ms) as response_info:
        limits_select.select_option(value=per_page)
    logger.info("  已设置药用辅料每页条数 value={}", per_page)
    response = response_info.value
    data = response.json()
    logger.debug("  getYfbListHc（药用辅料每页条数）HTTP={}", response.status)
    return data if isinstance(data, dict) else {}


def get_material_certificate_pagination_meta(
    browser_config: BrowserConfig,
    target_url: str,
    *,
    logger: logging.Logger,
) -> tuple[int, int]:
    """打开原辅包页、切换药用辅料 tab，将每页条数设为 50 后从 getYfbListHc 解析总页数与总条数。

    Returns:
        ``(pages, total)``；失败时返回 ``(0, 0)``。
    """
    url = (target_url or "").strip()
    if not url:
        logger.warning("  target_url 为空，无法获取药用辅料分页信息")
        return 0, 0

    content_id = content_id_from_url(url)
    if not content_id:
        logger.warning("  无法从 URL 解析 content_id: {}", url)
        return 0, 0
    logger.debug("  content_id={}", content_id)

    timeout_ms = int(getattr(browser_config, "page_timeout", 60000) or 60000)
    logger.info("  获取药用辅料分页信息: url={} timeout_ms={}", url, timeout_ms)

    try:
        with sync_playwright() as playwright:
            browser = create_browser(playwright, browser_config)
            context = create_browser_context(browser, browser_config)
            page = create_browser_page(context)
            try:
                page.set_default_timeout(timeout_ms)
                logger.info("  正在打开页面...")
                page.goto(url, timeout=timeout_ms)
                page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
                page.wait_for_load_state("networkidle", timeout=timeout_ms)
                content = page.locator(f"#{content_id}")
                content.wait_for(state="attached", timeout=10000)
                logger.info("  正在切换到药用辅料 tab 并监听 getYfbListHc...")
                switch_to_material_certificate_excipient_tab(
                    content,
                    page,
                    timeout_ms=timeout_ms,
                    logger=logger,
                )
                body_dict = set_material_certificate_laypage_limits_per_page(
                    content,
                    page,
                    "50",
                    timeout_ms=timeout_ms,
                    logger=logger,
                )
                pages, total, _ = _parse_list_payload(body_dict)
                logger.info("  药用辅料 tab getYfbListHc（50 条/页）pages={} total={}", pages, total)
                return pages, total
            finally:
                context.close()
                browser.close()
    except Exception as exc:
        logger.exception(
            "  获取药用辅料分页信息失败: {}",
            exc,
        )
        return 0, 0
