"""NMPA 审评进度 (在审品种) 页面解析与操作（``page_accept_review`` 模块）。

自包含 URL 解析、切 tab、年份下拉、分页条/页、分页与接口监听。
公开函数名与 tests/cde/2_accept_review/test_open_review_list 对齐,
供 worker 2_accept_review 与 get_review_total_count 使用。
"""

import logging
from typing import Any, Dict, List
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


def set_year_dropdown(content: Locator, value: str, logger: logging.Logger) -> None:
    """在 content 下设置年份。模拟点击：先点击下拉框展开，再点击 dl 下对应 dd 选项。

    Args:
        content: 列表页 content 容器定位器.
        value: 年份显示文本, 如 "2026", "2015及以前", "全部".
        logger: 日志器, 必填.
    """
    year_form = content.locator("select#year ~ .layui-form-select")
    year_input = year_form.locator(".layui-input.layui-unselect")
    year_input.wait_for(state="attached", timeout=50000)
    year_input.click(force=True)
    option = year_form.locator("dl.layui-anim dd").get_by_text(value, exact=True)
    option.wait_for(state="visible", timeout=50000)
    option.click(force=True)
    logger.info("  已设置 year 为: %s", value)


def fill_page_input(
    content: Locator,
    value: str,
    logger: logging.Logger,
    page_id: str = PAGE_ID,
) -> None:
    """在 content 下分页区填写页码输入框。

    Args:
        content: 列表页 content 容器定位器.
        value: 目标页码字符串.
        logger: 日志器, 必填.
        page_id: 分页外层 div 的 id, 默认 acceptVarietyInfoPage.
    """
    info_page = content.locator(f"#{page_id}")
    input_el = info_page.locator(".layui-input")
    input_el.wait_for(state="attached", timeout=50000)
    input_el.fill(value)
    logger.debug("  已填写页码输入框: %s", value)


def click_laypage_confirm(
    content: Locator,
    page: Page,
    logger: logging.Logger,
    timeout_ms: int = 60000,
) -> Dict[str, Any]:
    """在 layui-show 面板内点击分页「确定」, 监听 getMenuListHc。

    选择器与 test_open_review_list.click_laypage_confirm 一致,
    使用 .layui-laypage-skip .layui-laypage-btn。

    Args:
        content: 列表页 content 容器定位器.
        page: Playwright Page.
        logger: 日志器, 必填.
        timeout_ms: 等待响应超时毫秒.
    """
    btn_el = content.locator(".layui-laypage-skip .layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response("**/main/xxgk/getMenuListHc*", timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    logger.info("  已点击分页确认按钮, 已收到 getMenuListHc 响应")
    response = response_info.value
    data = response.json()
    logger.info("  分页接口 HTTP 状态: %s", response.status)
    return data


def set_laypage_limits_per_page(
    content: Locator,
    page: Page,
    per_page: str,
    page_id: str = PAGE_ID,
    timeout_ms: int = 600000,
    *,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """在分页区内将「条/页」下拉改为指定 value，并等待 getMenuListHc 响应。

    Args:
        content: 列表页 content 容器定位器.
        page: Playwright Page.
        per_page: ``select`` 的 value，如 ``"50"`` 表示 50 条/页.
        page_id: 分页区域所在元素 id，默认 ``acceptVarietyInfoPage``.
        timeout_ms: 等待响应超时毫秒.
        logger: 日志器, 必填.

    Returns:
        getMenuListHc 响应 JSON.
    """
    info_page = content.locator(f"#{page_id}")
    limits_select = info_page.locator(".layui-laypage-limits select")
    limits_select.wait_for(state="attached", timeout=50000)
    with page.expect_response("**/main/xxgk/getMenuListHc*", timeout=timeout_ms) as response_info:
        limits_select.select_option(value=per_page)
    logger.info("  已设置每页条数 value=%s", per_page)
    response = response_info.value
    data = response.json()
    logger.debug("  getMenuListHc 状态: %s", response.status)
    return data


def switch_to_review(
    browser_config: BrowserConfig,
    content: Locator,
    page: Page,
    logger: logging.Logger,
) -> None:
    """在 content 下点击「在审品种目录浏览」选项卡, 并等待 getMenuListHc 响应后再视为切换成功。

    Args:
        browser_config: 浏览器配置 (读取 page_timeout).
        content: 列表页 content 容器定位器.
        page: Playwright Page.
        logger: 日志器, 必填.
    """
    timeout_ms = getattr(browser_config, "page_timeout", 60000)
    tab_title = content.locator("div.layui-tab.layui-tab-card ul.layui-tab-title")
    tab_title.wait_for(state="attached", timeout=10000)
    review_tab = tab_title.locator("li").filter(has_text="在审品种目录浏览")
    review_tab.wait_for(state="visible", timeout=10000)
    with page.expect_response("**/main/xxgk/getMenuListHc*", timeout=timeout_ms) as response_info:
        review_tab.click(force=True)
    response = response_info.value
    logger.info("  切换在审 tab 后 getMenuListHc HTTP 状态: %s", response.status)
    logger.info("  已切换到在审品种目录浏览选项卡")


def get_year_dropdown_options(content: Locator) -> List[Dict[str, str]]:
    """在 content 下获取 id=year 下拉选项，返回 [{value, text}, ...]。

    Args:
        content: 列表页 content 容器定位器.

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


def ensure_year_dropdown_option(content: Locator, value: str, logger: logging.Logger) -> None:
    """校验年份下拉框已加载且包含目标选项。

    Args:
        content: 列表页 content 容器定位器.
        value: 目标年份显示文本，例如 ``"2026"``、``"全部"``。
        logger: 日志器，用于记录下拉选项内容与失败原因。

    Raises:
        RuntimeError: 年份下拉选项为空，或目标年份不存在。
    """
    options = get_year_dropdown_options(content)
    option_texts = [item["text"] for item in options if item.get("text")]
    logger.info("  year 下拉选项: %s", "、".join(option_texts) if option_texts else "(空)")
    if not option_texts:
        message = "year 下拉选项为空，页面可能未加载完成"
        logger.error("  %s", message)
        raise RuntimeError(message)
    if value not in option_texts:
        message = f"year 下拉选项中不存在配置值: {value}"
        logger.error("  %s，可用选项: %s", message, "、".join(option_texts))
        raise RuntimeError(message)


def get_review_total_count(
    browser_config: BrowserConfig,
    target_url: str,
    year_range: str,
    logger: logging.Logger,
) -> int:
    """打开在审品种页面，切换在审 tab、设置年份与每页 50 条，从 getMenuListHc 响应 data.pages 解析总页数。

    Args:
        browser_config: 浏览器配置 (含 page_timeout, headless 等).
        target_url: CDE 列表页 URL.
        year_range: 年份筛选字符串.
        logger: 日志器, 必填, 用于步骤与异常记录.
    """
    timeout_ms = getattr(browser_config, "page_timeout", 600000)
    logger.info(
        "  获取在审品种总页数: target_url=%s, year_range=%r, timeout_ms=%d",
        target_url,
        year_range,
        timeout_ms,
    )

    content_id = content_id_from_url(target_url)
    if not content_id:
        logger.warning("  无法从 target_url 解析 content_id: %s", target_url)
        return 0

    try:
        with sync_playwright() as playwright:
            logger.info("  创建浏览器实例 (headless=%s)", getattr(browser_config, "headless", True))
            browser = create_browser(playwright, browser_config)
            context = create_browser_context(browser, browser_config)
            page = create_browser_page(context)
            page.set_default_timeout(timeout_ms)

            logger.info("  加载页面: %s", target_url)
            page.goto(target_url, timeout=timeout_ms)
            page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
            page.wait_for_load_state("networkidle", timeout=timeout_ms)

            # 在 id=content_xxx 容器内检索
            content = page.locator(f"#{content_id}")
            content.wait_for(state="attached", timeout=10000)
            logger.info("  已定位 content: %s", content_id)

            # 切换到在审品种目录浏览选项卡
            switch_to_review(browser_config, content, page, logger)

            # 设置年份筛选
            year_val = str(year_range).strip() if year_range else "全部"
            if year_val:
                ensure_year_dropdown_option(content, year_val, logger)
                logger.info("  设置年份筛选: %s", year_val)
                set_year_dropdown(content, year_val, logger)

            logger.info("  设置每页条数为 50 并等待列表接口")
            data = set_laypage_limits_per_page(
                content, page, "50", timeout_ms=timeout_ms, logger=logger
            )
            # 解析响应 JSON，获取总页数
            inner = data.get("data") or {}
            pages = int(inner.get("pages", 0) or 0)
            logger.info("  API 响应: pages=%d", pages)

            context.close()
            browser.close()
            logger.info("  获取在审品种总页数完成: %d", pages)
            return pages
    except Exception as e:
        logger.error("  获取在审品种总页数失败: %s", e, exc_info=True)
        return 0
