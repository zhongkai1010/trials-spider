"""NMPA CDE 列表页公共解析与操作。

content_id_from_url、set_year_dropdown、click_and_get_response_data、
fill_page_input、click_laypage_confirm 等，供 page_accepted、page_review 使用。
"""

import logging
from typing import Optional
from urllib.parse import urlparse

from playwright.sync_api import Locator, Page

PAGE_ID = "acceptVarietyInfoPage"


def content_id_from_url(target_url: str) -> str:
    """从 target_url 提取 content 容器 id。如 listpage/xxx -> content_xxx。"""
    parsed = urlparse(target_url)
    path = parsed.path.rstrip("/")
    segment = path.split("/")[-1] if path else ""
    return f"content_{segment}" if segment else ""


def set_year_dropdown(content: Locator, value: str, logger: Optional[logging.Logger] = None) -> None:
    """在 content 下设置年份。模拟点击：先点击下拉框展开，再点击 dl 下对应 dd 选项。"""
    year_form = content.locator("select#year ~ .layui-form-select")
    year_input = year_form.locator(".layui-input.layui-unselect")
    year_input.wait_for(state="attached", timeout=50000)
    year_input.click(force=True)
    option = year_form.locator("dl.layui-anim dd").get_by_text(value, exact=True)
    option.wait_for(state="visible", timeout=50000)
    option.click(force=True)
    if logger:
        logger.info("  已设置 year 为: %s", value)


def click_and_get_response_data(
    content: Locator,
    page: Page,
    button_selector: str,
    response_url_pattern: str,
    timeout_ms: int = 60000,
    logger: Optional[logging.Logger] = None,
) -> dict:
    """点击按钮，监听指定请求返回，解析并返回响应 JSON。"""
    btn = content.locator(button_selector)
    with page.expect_response(response_url_pattern, timeout=timeout_ms) as response_info:
        btn.click(force=True)
    if logger:
        logger.info("  已点击按钮: %s", button_selector)
    response = response_info.value
    return response.json()


def fill_page_input(
    content: Locator,
    value: str,
    page_id: str = PAGE_ID,
    logger: Optional[logging.Logger] = None,
) -> None:
    """在 content 下分页区填写页码输入框。"""
    info_page = content.locator(f"#{page_id}")
    input_el = info_page.locator(".layui-input")
    input_el.wait_for(state="attached", timeout=50000)
    input_el.fill(value)
    if logger:
        logger.debug("  已填写页码输入框: %s", value)


def click_laypage_confirm(
    content: Locator,
    page: Page,
    page_id: str = PAGE_ID,
    timeout_ms: int = 60000,
    logger: Optional[logging.Logger] = None,
) -> dict:
    """点击分页确认按钮，监听 getMenuListHc 请求返回，解析并返回响应 JSON。"""
    info_page = content.locator(f"#{page_id}")
    btn_el = info_page.locator(".layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response("**/main/xxgk/getMenuListHc*", timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    if logger:
        logger.debug("  已点击分页确认按钮")
    response = response_info.value
    data = response.json()
    if logger:
        logger.debug("  分页请求完成 (状态: %s)", response.status)
    return data
