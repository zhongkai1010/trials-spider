"""NMPA 受理品种目录页面解析与操作。

自包含 URL 解析、年份下拉、分页填写、接口监听与受理查询, 供 worker 1_accepted 与 get_accepted_total_count 使用。
"""

import logging
from typing import Dict, List, Optional
from urllib.parse import urlparse

from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from playwright.sync_api import Locator, Page, sync_playwright

PAGE_ID = "acceptVarietyInfoPage"


def content_id_from_url(target_url: str) -> str:
    """从 target_url 提取 content 容器 id。如 listpage/xxx -> content_xxx。"""
    parsed = urlparse(target_url)
    path = parsed.path.rstrip("/")
    segment = path.split("/")[-1] if path else ""
    return f"content_{segment}" if segment else ""


def get_year_dropdown_options(content: Locator) -> List[Dict[str, str]]:
    """读取 content 下年份下拉框的原生 option 列表。

    Args:
        content: 列表页 content 容器定位器。

    Returns:
        年份选项列表，每项包含 ``value`` 与 ``text``。
    """
    year_select = content.locator("#year")
    year_select.wait_for(state="attached", timeout=10000)
    options = year_select.locator("option").evaluate_all(
        "nodes => nodes.map(n => ({ value: n.value, text: n.textContent?.trim() || '' }))"
    )
    return [
        {"value": str(option.get("value") or ""), "text": str(option.get("text") or "")}
        for option in options
        if isinstance(option, dict)
    ]


def ensure_year_dropdown_option(
    content: Locator,
    value: str,
    logger: Optional[logging.Logger] = None,
) -> None:
    """校验年份下拉框已加载且包含目标选项。

    Args:
        content: 列表页 content 容器定位器。
        value: 目标年份显示文本，例如 ``"2026"``、``"全部"``。
        logger: 可选日志器；提供时记录下拉选项内容与失败原因。

    Raises:
        RuntimeError: 年份下拉选项为空，或目标年份不存在。
    """
    options = get_year_dropdown_options(content)
    option_texts = [item["text"] for item in options if item.get("text")]
    if logger:
        logger.info("  year 下拉选项: %s", "、".join(option_texts) if option_texts else "(空)")
    if not option_texts:
        message = "year 下拉选项为空，页面可能未加载完成"
        if logger:
            logger.error("  %s", message)
        raise RuntimeError(message)
    if value not in option_texts:
        message = f"year 下拉选项中不存在配置值: {value}"
        if logger:
            logger.error("  %s，可用选项: %s", message, "、".join(option_texts))
        raise RuntimeError(message)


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


def search_and_get_response_data(
    content: Locator,
    page: Page,
    timeout_ms: int = 600000,
    logger: Optional[logging.Logger] = None,
) -> dict:
    """点击受理品种查询按钮，监听 getMenuListHc 请求返回，解析并返回响应 JSON。"""
    return click_and_get_response_data(
        content,
        page,
        button_selector='button.searchBtn[onclick*="getAcceptList"]',
        response_url_pattern="**/main/xxgk/getMenuListHc*",
        timeout_ms=timeout_ms,
        logger=logger,
    )


def get_accepted_total_count(
    browser_config: BrowserConfig,
    target_url: str,
    year_range: str,
    logger: Optional[logging.Logger] = None,
) -> int:
    """打开受理品种目录页面，设置年份并查询，从 API 响应 data.data.pages 解析总页数。

    Args:
        browser_config: 浏览器配置 (含 headless, page_timeout 等).
        target_url: CDE 受理品种列表页 URL.
        year_range: 年份筛选, 如 "2026", "2015及以前", 空或 "全部" 表示不筛选.
        logger: 可选日志.

    Returns:
        解析得到的总页数, 失败返回 0.
    """
    timeout_ms = getattr(browser_config, "page_timeout", 600000)
    if logger:
        logger.info(
            "  获取受理品种总页数: target_url=%s, year_range=%r, timeout_ms=%d",
            target_url,
            year_range,
            timeout_ms,
        )

    content_id = content_id_from_url(target_url)
    if not content_id:
        if logger:
            logger.warning("  无法从 target_url 解析 content_id: %s", target_url)
        return 0
    if logger:
        logger.info("  解析 content_id: %s", content_id)

    try:
        with sync_playwright() as playwright:
            if logger:
                logger.info("  创建浏览器实例 (headless=%s)", getattr(browser_config, "headless", True))
            browser = create_browser(playwright, browser_config)
            context = create_browser_context(browser, browser_config)
            page = create_browser_page(context)
            page.set_default_timeout(timeout_ms)

            if logger:
                logger.info("  加载页面: %s", target_url)
            page.goto(target_url, timeout=timeout_ms)
            page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
            page.wait_for_load_state("networkidle", timeout=timeout_ms)
            if logger:
                logger.info("  页面加载完成")

            content = page.locator(f"#{content_id}")
            content.wait_for(state="attached", timeout=10000)
            if logger:
                logger.info("  content 容器已就绪: #%s", content_id)

            year_val = str(year_range).strip() if year_range else "全部"
            if year_val:
                if logger:
                    logger.info("  设置年份筛选: %s", year_val)
                set_year_dropdown(content, year_val, logger)

            data = search_and_get_response_data(content, page, timeout_ms, logger)
            inner = data.get("data") or {}
            pages = int(inner.get("pages", 0) or 0)
            if logger:
                logger.info("  API 响应: pages=%d", pages)

            context.close()
            browser.close()
            if logger:
                logger.info("  获取受理品种总页数完成: %d", pages)
            return pages
    except Exception as e:
        if logger:
            logger.error("  获取受理品种总页数失败: %s", e, exc_info=True)
        return 0
