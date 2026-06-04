"""CDE 共性问题公示页：layui tab、分页与 getCommonQuestionList。

与 ``tests/cde/9_problem/test_open_problem_list.py`` 一致；tab 标题使用 ``ul.layui-tab-title``。
"""

import logging
from typing import Any

from playwright.sync_api import Locator, Page

GET_COMMON_QUESTION_LIST_API = "**/main/xxgk/getCommonQuestionList*"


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


def records_from_common_question_response(data: dict[str, Any]) -> list[dict[str, Any]]:
    """从 getCommonQuestionList 响应 JSON 中取出 ``data.records`` 列表。

    Args:
        data: 接口顶层 ``response.json()`` 对象。

    Returns:
        ``records`` 中字典元素组成的列表。
    """
    inner = data.get("data")
    if not isinstance(inner, dict):
        inner = {}
    raw = inner.get("records")
    if not isinstance(raw, list):
        return []
    return [r for r in raw if isinstance(r, dict)]


def cap_problem_pages(pages: int, max_pages: int) -> int:
    """按配置 ``max_pages`` 截断总页数；``max_pages < 0`` 表示不限制。

    Args:
        pages: 接口返回的总页数。
        max_pages: 配置上限；小于 0 时不截断。

    Returns:
        实际要处理的页数。
    """
    if pages <= 0:
        return 0
    if max_pages < 0:
        return pages
    return min(pages, max_pages)


def read_layui_tab_title_labels(content: Locator) -> list[str]:
    """读取 ``ul.layui-tab-title`` 下各 ``li`` 的可见文本（顺序与 DOM 一致）。

    Args:
        content: 列表页 ``content_*`` 根定位器。

    Returns:
        标签文案列表；无节点时返回空列表。
    """
    ul = content.locator("ul.layui-tab-title")
    ul.wait_for(state="attached", timeout=10000)
    items = ul.locator("li")
    count = items.count()
    labels: list[str] = []
    for index in range(count):
        text = items.nth(index).inner_text()
        labels.append(text.strip())
    return labels


def click_problem_tab_listen(
    content: Locator,
    page: Page,
    tab_name: str,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> dict[str, Any]:
    """点击指定 tab，在点击前监听 getCommonQuestionList，返回 JSON。

    Args:
        content: 列表页 content 根定位器。
        page: Playwright 页面对象。
        tab_name: tab 文案，与 ``li`` 可见文本一致。
        timeout_ms: 等待接口超时（毫秒）。
        logger: 日志器。

    Returns:
        接口 JSON 对象。
    """
    tab_title = content.locator("ul.layui-tab-title")
    tab_title.wait_for(state="attached", timeout=10000)
    tab = tab_title.locator("li").filter(has_text=tab_name)
    tab.wait_for(state="visible", timeout=10000)
    with page.expect_response(GET_COMMON_QUESTION_LIST_API, timeout=timeout_ms) as response_info:
        tab.click(force=True)
    response = response_info.value
    body = response.json()
    logger.debug("  已点击共性问题 tab={} HTTP={}", tab_name, response.status)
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
    logger.debug("  已填写共性问题分页页码: {}", page_number)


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
    logger.debug("  getCommonQuestionList 分页 HTTP={}", response.status)
    return data if isinstance(data, dict) else {}
