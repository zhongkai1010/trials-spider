"""CDE 共性问题公示页：三 tab、分页与 getCommonQuestionList 响应解析。

与 ``tests/cde/9_problem/test_open_problem_list.py`` 一致。
"""

import logging
from typing import Any

from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from playwright.sync_api import Locator, Page, sync_playwright
from utils.page_accept import content_id_from_url

GET_COMMON_QUESTION_LIST_API = "**/main/xxgk/getCommonQuestionList*"

PROBLEM_FIRST_TAB = "受理共性问题"
PROBLEM_TAB_SWITCH_ORDER = ("常见一般性技术问题", "化学仿制药共性问题")


def problem_active_panel(content: Locator) -> Locator:
    """获取当前 ``layui-show`` 的 tab 面板（含分页条）。

    Args:
        content: 列表页 ``content_*`` 根定位器。

    Returns:
        当前可见面板。
    """
    panel = content.locator(".layui-tab-content > .layui-tab-item.layui-show")
    panel.wait_for(state="attached", timeout=10000)
    return panel


def pages_from_common_question_response(data: dict[str, Any]) -> int:
    """从 getCommonQuestionList 响应中读取 ``data.pages``。"""
    if not isinstance(data, dict):
        return 0
    inner = data.get("data")
    if not isinstance(inner, dict):
        inner = {}
    return int(inner.get("pages", 0) or 0)


def switch_problem_tab(
    content: Locator,
    page: Page,
    tab_name: str,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """点击指定 tab，监听 getCommonQuestionList 并返回 JSON。

    Args:
        content: 列表页 content 根定位器。
        page: Playwright 页面对象。
        tab_name: tab 文案（与页面 ``li`` 可见文本一致）。
        timeout_ms: 等待接口超时（毫秒）。
        logger: 日志器。

    Returns:
        接口 JSON 对象。
    """
    tab_title = content.locator(".layui-tab-title")
    tab_title.wait_for(state="attached", timeout=10000)
    tab = tab_title.locator("li").filter(has_text=tab_name)
    tab.wait_for(state="visible", timeout=10000)
    with page.expect_response(GET_COMMON_QUESTION_LIST_API, timeout=timeout_ms) as response_info:
        tab.click(force=True)
    response = response_info.value
    body = response.json()
    logger.debug("  已切换共性问题 tab=%s HTTP=%s", tab_name, response.status)
    return body if isinstance(body, dict) else {}


def fill_problem_page_input(content: Locator, page_number: int, *, logger: logging.Logger) -> None:
    """在当前 tab 面板分页区填写页码。

    Args:
        content: 列表页 content 根定位器。
        page_number: 1 起始页码。
        logger: 日志器。
    """
    panel = problem_active_panel(content)
    input_el = panel.locator(".layui-laypage-skip .layui-input")
    input_el.wait_for(state="attached", timeout=10000)
    input_el.fill(str(page_number))
    logger.debug("  已填写共性问题分页页码: %s", page_number)


def click_problem_laypage_confirm(
    content: Locator,
    page: Page,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """点击分页确定并监听 getCommonQuestionList，返回 JSON。

    Args:
        content: 列表页 content 根定位器。
        page: Playwright 页面对象。
        timeout_ms: 等待接口超时（毫秒）。
        logger: 日志器。

    Returns:
        接口 JSON 对象。
    """
    panel = problem_active_panel(content)
    btn_el = panel.locator(".layui-laypage-skip .layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response(GET_COMMON_QUESTION_LIST_API, timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    response = response_info.value
    data = response.json()
    logger.debug("  getCommonQuestionList 分页 HTTP=%s", response.status)
    return data if isinstance(data, dict) else {}


def get_problem_tabs_pages(
    browser_config: BrowserConfig,
    target_url: str,
    *,
    logger: logging.Logger,
) -> list[tuple[str, int]]:
    """打开共性问题列表页，依次解析三个 tab 的接口总页数。

    Args:
        browser_config: 浏览器配置。
        target_url: 列表页 URL。
        logger: 日志器。

    Returns:
        ``[(tab_name, pages), ...]`` 顺序与测试脚本一致；失败时返回空列表。
    """
    url = (target_url or "").strip()
    if not url:
        logger.warning("  target_url 为空，无法获取共性问题各 tab 页数")
        return []

    content_id = content_id_from_url(url)
    if not content_id:
        logger.warning("  无法从 URL 解析 content_id: %s", url)
        return []
    logger.debug("  content_id=%s", content_id)

    timeout_ms = int(getattr(browser_config, "page_timeout", 60000) or 60000)
    logger.info("  获取共性问题各 tab 页数: url=%s timeout_ms=%d", url, timeout_ms)

    out: list[tuple[str, int]] = []

    try:
        with sync_playwright() as playwright:
            browser = create_browser(playwright, browser_config)
            context = create_browser_context(browser, browser_config)
            page = create_browser_page(context)
            try:
                logger.info("  正在打开页面并监听 getCommonQuestionList 首次响应...")
                with page.expect_response(GET_COMMON_QUESTION_LIST_API, timeout=timeout_ms) as first_info:
                    page.goto(url, timeout=timeout_ms)
                first = first_info.value
                first_body = first.json()
                first_dict = first_body if isinstance(first_body, dict) else {}
                p0 = pages_from_common_question_response(first_dict)
                out.append((PROBLEM_FIRST_TAB, p0))
                logger.info("  tab「%s」pages=%d HTTP=%s", PROBLEM_FIRST_TAB, p0, first.status)

                content = page.locator(f"#{content_id}")
                content.wait_for(state="attached", timeout=10000)

                for tab_name in PROBLEM_TAB_SWITCH_ORDER:
                    data = switch_problem_tab(
                        content,
                        page,
                        tab_name,
                        timeout_ms=timeout_ms,
                        logger=logger,
                    )
                    pn = pages_from_common_question_response(data)
                    out.append((tab_name, pn))
                    logger.info("  tab「%s」pages=%d", tab_name, pn)
            finally:
                context.close()
                browser.close()
    except Exception as exc:
        logger.error("  获取共性问题 tab 页数失败: %s", exc, exc_info=True)
        return []

    return out
