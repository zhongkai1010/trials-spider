"""CDE 直接行政审批任务公示：切换标签、遍历 splxtypeApp 并拉取 getApprovalList 数据。"""

import logging
from typing import Any

from playwright.sync_api import Locator, Page, TimeoutError as PlaywrightTimeoutError, sync_playwright

from apps.cde.utils.page_accept import content_id_from_url
from apps.cde.utils.page_review_new import open_url_and_wait_new_task_list
from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page

GET_APPROVAL_LIST_API = "https://www.cde.org.cn/main/xxgk/getApprovalList*"


def _parse_approval_list_records_from_response(response: Any) -> list[dict[str, Any]]:
    """解析 getApprovalList 响应中的列表数据。

    当前接口约定 ``data`` 为对象数组：``{"code":200,"data":[{...},...]}``，无 ``records`` 嵌套。
    若 ``data`` 为带 ``records`` 的旧结构，仍尝试读取 ``data["records"]``。
    """
    try:
        body = response.json()
    except Exception:
        return []
    if not isinstance(body, dict):
        return []
    data = body.get("data")
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    if isinstance(data, dict):
        recs = data.get("records")
        if isinstance(recs, list):
            return [r for r in recs if isinstance(r, dict)]
    recs = body.get("records")
    if isinstance(recs, list):
        return [r for r in recs if isinstance(r, dict)]
    return []


def switch_to_direct_approval_tab(content: Locator, page: Page, *, timeout_ms: int, logger: logging.Logger) -> None:
    """切换到「直接行政审批任务公示」选项卡。"""
    tab_title = content.locator("div.layui-tab.layui-tab-card ul.layui-tab-title")
    tab_title.wait_for(state="attached", timeout=10000)
    direct_tab = tab_title.locator("li[lay-id='directApproval']")
    direct_tab.wait_for(state="visible", timeout=10000)
    direct_tab.click(force=True)
    logger.info("  已切换到「直接行政审批任务公示」标签")
    page.wait_for_load_state("networkidle", timeout=timeout_ms)
    direct_panel = content.locator(".layui-tab-item.layui-show .directAppSearch")
    direct_panel.wait_for(state="visible", timeout=10000)
    content.locator("select#splxtypeApp ~ .layui-form-select").wait_for(state="visible", timeout=10000)


def open_layui_select(select_form: Locator) -> None:
    """展开 layui 渲染后的下拉框。"""
    select_form.wait_for(state="visible", timeout=10000)
    select_form.click(force=True)

    dropdown = select_form.locator("dl.layui-anim")
    try:
        dropdown.wait_for(state="visible", timeout=1000)
    except PlaywrightTimeoutError:
        select_form.evaluate("node => node.classList.add('layui-form-selected')")
        dropdown.wait_for(state="visible", timeout=5000)


def get_splxtype_app_options(content: Locator) -> list[dict[str, str]]:
    """读取 ``#splxtypeApp`` 下拉选项。"""
    splx_select = content.locator("select#splxtypeApp")
    splx_select.wait_for(state="attached", timeout=10000)
    options = splx_select.locator("option").evaluate_all(
        "nodes => nodes.map(n => ({ value: n.value, text: n.textContent?.trim() || '' }))"
    )
    return options


def set_splxtype_app_option_and_fetch_records(
    content: Locator,
    page: Page,
    option: dict[str, str],
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> list[dict[str, Any]]:
    """设置 splxtypeApp 公示类型并返回本次 getApprovalList 的 records。"""
    splx_form = content.locator("select#splxtypeApp ~ .layui-form-select")
    open_layui_select(splx_form)

    option_el = splx_form.locator("dl.layui-anim dd").get_by_text(option["text"], exact=True)
    option_el.wait_for(state="visible", timeout=5000)

    logger.info("  正在设置 splxtypeApp 并监听 getApprovalList: %r", option.get("text"))
    with page.expect_response(GET_APPROVAL_LIST_API, timeout=timeout_ms) as response_info:
        option_el.click(force=True)

    response = response_info.value
    records = _parse_approval_list_records_from_response(response)
    logger.info("  getApprovalList HTTP=%s records=%d", response.status, len(records))
    return records


def scrape_review_direct_list_batches(
    browser_config: BrowserConfig,
    target_url: str,
    *,
    logger: logging.Logger,
) -> list[tuple[dict[str, str], list[dict[str, Any]]]]:
    """切换直接行政审批标签并遍历公示类型，收集各次 getApprovalList 数据。

    Args:
        browser_config: 浏览器配置。
        target_url: 列表页 URL。
        logger: 日志器。

    Returns:
        每项为 ``({"publicity_type": 选项展示文案}, records)``。
    """
    url = (target_url or "").strip()
    if not url:
        raise ValueError("target_url 为空")

    content_id = content_id_from_url(url)
    if not content_id:
        raise ValueError(f"无法从 URL 解析 content 容器 id: {url!r}")

    timeout_ms = int(getattr(browser_config, "page_timeout", 60000) or 60000)
    batches: list[tuple[dict[str, str], list[dict[str, Any]]]] = []

    with sync_playwright() as playwright:
        browser = create_browser(playwright, browser_config)
        context = create_browser_context(browser, browser_config)
        page = create_browser_page(context)
        try:
            open_url_and_wait_new_task_list(page, url, timeout_ms=timeout_ms, logger=logger)
            page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
            page.wait_for_load_state("networkidle", timeout=timeout_ms)

            content = page.locator(f"#{content_id}")
            content.wait_for(state="attached", timeout=10000)

            switch_to_direct_approval_tab(content, page, timeout_ms=timeout_ms, logger=logger)

            splx_options = get_splxtype_app_options(content)
            logger.info("  splxtypeApp 选项数: %d", len(splx_options))

            for opt in splx_options:
                logger.info("-" * 60)
                records = set_splxtype_app_option_and_fetch_records(
                    content, page, opt, timeout_ms=timeout_ms, logger=logger
                )
                batches.append(({"publicity_type": opt["text"]}, records))
        finally:
            context.close()
            browser.close()

    return batches
