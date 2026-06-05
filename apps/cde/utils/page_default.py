"""CDE 临床试验默示许可列表页：分页在 ``#clinicalTrialsPage`` 内，接口 getCliniCalList。

与 ``tests/cde/10_default/test_open_default_list.py`` 一致。
"""

import logging
from typing import Any

from playwright.sync_api import Locator, Page, sync_playwright

from apps.cde.utils.page_accept import content_id_from_url
from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page

CLINICAL_TRIALS_PAGE_ID = "clinicalTrialsPage"
GET_CLINICAL_LIST_API = "**/main/xxgk/getCliniCalList*"


def default_clinical_trials_panel(content: Locator) -> Locator:
    """默示许可列表分页所在容器 ``#clinicalTrialsPage``。

    Args:
        content: 列表页 ``content_*`` 根定位器。

    Returns:
        临床试验列表子区域定位器。
    """
    panel = content.locator(f"#{CLINICAL_TRIALS_PAGE_ID}")
    panel.wait_for(state="attached", timeout=10000)
    return panel


def _parse_list_payload(data: dict[str, Any]) -> tuple[int, int, list[dict[str, Any]]]:
    """从 getCliniCalList 顶层 JSON 解析总页数、总条数与 records。"""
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


def fill_default_page_input(content: Locator, value: str, *, logger: logging.Logger) -> None:
    """在 ``#clinicalTrialsPage`` 内分页区填写页码。

    Args:
        content: 列表页 ``content_*`` 根定位器。
        value: 页码字符串。
        logger: 日志器。
    """
    info_page = default_clinical_trials_panel(content)
    input_el = info_page.locator(".layui-laypage-skip .layui-input")
    input_el.wait_for(state="attached", timeout=10000)
    input_el.fill(value)
    logger.debug("  已填写默示许可分页页码: {}", value)


def click_default_laypage_confirm(
    content: Locator,
    page: Page,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """点击分页确定并监听 getCliniCalList，返回 JSON。"""
    info_page = default_clinical_trials_panel(content)
    btn_el = info_page.locator(".layui-laypage-skip .layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response(GET_CLINICAL_LIST_API, timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    logger.debug("  已点击默示许可分页确认按钮")
    response = response_info.value
    data = response.json()
    logger.debug("  getCliniCalList 完成 HTTP={}", response.status)
    return data if isinstance(data, dict) else {}


def set_default_laypage_limits_per_page(
    content: Locator,
    page: Page,
    per_page: str,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """在 ``#clinicalTrialsPage`` 内将「条/页」下拉改为指定 value，并等待 getCliniCalList。

    Args:
        content: 列表页 ``content_*`` 根定位器。
        page: Playwright Page。
        per_page: ``select`` 的 value，如 ``"50"`` 表示 50 条/页。
        timeout_ms: 等待接口超时（毫秒）。
        logger: 日志器。

    Returns:
        getCliniCalList 响应 JSON（dict；非 dict 时返回空 dict）。
    """
    info_page = default_clinical_trials_panel(content)
    limits_select = info_page.locator(".layui-laypage-limits select")
    limits_select.wait_for(state="attached", timeout=120000)
    with page.expect_response(GET_CLINICAL_LIST_API, timeout=timeout_ms) as response_info:
        limits_select.select_option(value=per_page)
    logger.info("  已设置默示许可每页条数 value={}", per_page)
    response = response_info.value
    data = response.json()
    logger.debug("  getCliniCalList（每页条数）HTTP={}", response.status)
    return data if isinstance(data, dict) else {}


def get_default_pagination_meta(
    browser_config: BrowserConfig,
    target_url: str,
    *,
    logger: logging.Logger,
) -> tuple[int, int]:
    """打开默示许可列表页，将每页条数设为 50 后从 getCliniCalList 响应解析总页数与总条数。

    Args:
        browser_config: 浏览器配置。
        target_url: 列表页 URL。
        logger: 日志器。

    Returns:
        ``(pages, total)``；失败时返回 ``(0, 0)``。
    """
    url = (target_url or "").strip()
    if not url:
        logger.warning("  target_url 为空，无法获取默示许可分页信息")
        return 0, 0

    content_id = content_id_from_url(url)
    if not content_id:
        logger.warning("  无法从 URL 解析 content_id: {}", url)
        return 0, 0
    logger.debug("  content_id={}", content_id)

    timeout_ms = int(getattr(browser_config, "page_timeout", 60000) or 60000)
    logger.info("  获取默示许可分页信息: url={} timeout_ms={}", url, timeout_ms)

    try:
        with sync_playwright() as playwright:
            browser = create_browser(playwright, browser_config)
            context = create_browser_context(browser, browser_config)
            page = create_browser_page(context)
            try:
                logger.info("  正在打开默示许可列表页...")
                page.goto(url, timeout=timeout_ms)
                content = page.locator(f"#{content_id}")
                content.wait_for(state="attached", timeout=10000)
                body_dict = set_default_laypage_limits_per_page(
                    content,
                    page,
                    "50",
                    timeout_ms=timeout_ms,
                    logger=logger,
                )
                pages, total, _ = _parse_list_payload(body_dict)
                logger.info(
                    "  getCliniCalList（50 条/页）pages={} total={}",
                    pages,
                    total,
                )
                return pages, total
            finally:
                context.close()
                browser.close()
    except Exception as exc:
        logger.exception(
            "  获取默示许可分页信息失败: {}",
            exc,
        )
        return 0, 0
