"""NMPA 受理品种目录页面解析与操作（``page_accept`` 模块）。

自包含 URL 解析、年份下拉、分页条/页、分页填写、接口监听, 供 worker 1_accept 与 get_accepted_total_count 使用。
"""

import logging
from typing import Dict, List
from urllib.parse import urlparse

from playwright.sync_api import Locator, Page, sync_playwright

from common.browser import BrowserConfig
from common.browser_sync import create_browser, create_browser_context, create_browser_page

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
    logger: logging.Logger,
) -> None:
    """校验年份下拉框已加载且包含目标选项。

    Args:
        content: 列表页 content 容器定位器。
        value: 目标年份显示文本，例如 ``"2026"``、``"全部"``。
        logger: 日志器；记录下拉选项内容与失败原因。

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


def set_year_dropdown(content: Locator, value: str, logger: logging.Logger) -> None:
    """在 content 下设置年份。模拟点击：先点击下拉框展开，再点击 dl 下对应 dd 选项。

    Args:
        content: 列表页 content 容器定位器。
        value: 目标年份显示文本（与 layui 下拉项文案一致）。
        logger: 日志器。
    """
    year_form = content.locator("select#year ~ .layui-form-select")
    year_input = year_form.locator(".layui-input.layui-unselect")
    year_input.wait_for(state="attached", timeout=120000)
    year_input.click(force=True)
    option = year_form.locator("dl.layui-anim dd").get_by_text(value, exact=True)
    option.wait_for(state="visible", timeout=120000)
    option.click(force=True)
    logger.info("  已设置 year 为: %s", value)


def fill_page_input(
    content: Locator,
    value: str,
    page_id: str = PAGE_ID,
    *,
    logger: logging.Logger,
) -> None:
    """在 content 下分页区填写页码输入框。

    Args:
        content: 列表页 content 容器定位器。
        value: 目标页码字符串。
        page_id: 分页区域所在元素 id，默认 ``acceptVarietyInfoPage``。
        logger: 日志器。
    """
    info_page = content.locator(f"#{page_id}")
    input_el = info_page.locator(".layui-input")
    input_el.wait_for(state="attached", timeout=50000)
    input_el.fill(value)
    logger.debug("  已填写页码输入框: %s", value)


def click_laypage_confirm(
    content: Locator,
    page: Page,
    page_id: str = PAGE_ID,
    timeout_ms: int = 60000,
    *,
    logger: logging.Logger,
) -> dict:
    """点击分页确认按钮，监听 getMenuListHc 请求返回，解析并返回响应 JSON。

    Args:
        content: 列表页 content 容器定位器。
        page: Playwright Page。
        page_id: 分页区域所在元素 id，默认 ``acceptVarietyInfoPage``。
        timeout_ms: 等待响应超时（毫秒）。
        logger: 日志器。
    """
    info_page = content.locator(f"#{page_id}")
    btn_el = info_page.locator(".layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response("**/main/xxgk/getMenuListHc*", timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    logger.debug("  已点击分页确认按钮")
    response = response_info.value
    data = response.json()
    logger.debug("  分页请求完成 (状态: %s)", response.status)
    return data


def set_laypage_limits_per_page(
    content: Locator,
    page: Page,
    per_page: str,
    page_id: str = PAGE_ID,
    timeout_ms: int = 120000,
    *,
    logger: logging.Logger,
) -> dict:
    """在分页区内将「条/页」下拉改为指定 value，并等待 getMenuListHc 响应。

    Args:
        content: 列表页 content 容器定位器。
        page: Playwright Page。
        per_page: ``select`` 的 value，如 ``"50"`` 表示 50 条/页。
        page_id: 分页区域所在元素 id，默认 ``acceptVarietyInfoPage``。
        timeout_ms: 等待响应超时（毫秒）。
        logger: 日志器。

    Returns:
        getMenuListHc 响应 JSON。
    """
    info_page = content.locator(f"#{page_id}")
    limits_select = info_page.locator(".layui-laypage-limits select")
    limits_select.wait_for(state="attached", timeout=120000)
    with page.expect_response("**/main/xxgk/getMenuListHc*", timeout=timeout_ms) as response_info:
        limits_select.select_option(value=per_page)
    logger.info("  已设置每页条数 value=%s", per_page)
    response = response_info.value
    data = response.json()
    logger.debug("  getMenuListHc 状态: %s", response.status)
    return data


def get_accepted_total_count(
    browser_config: BrowserConfig,
    target_url: str,
    year_range: str,
    logger: logging.Logger,
) -> int:
    """打开受理品种目录页面，设置年份与每页 50 条，从 getMenuListHc 响应 data.pages 解析总页数。

    设置年份前会读取 ``#year`` 下原生 option 列表（确保下拉已渲染），
    不对 ``year_range`` 是否出现在选项中做校验；与 worker 内 ``ensure_year_dropdown_option`` 路径不同。

    Args:
        browser_config: 浏览器配置 (含 headless, page_timeout 等).
        target_url: CDE 受理品种列表页 URL.
        year_range: 年份筛选, 如 "2026", "2015及以前", 空或 "全部" 表示不筛选.
        logger: 日志器.

    Returns:
        解析得到的总页数, 失败返回 0.
    """
    timeout_ms = getattr(browser_config, "page_timeout", 120000)
    logger.info(
        "  获取受理品种总页数: target_url=%s, year_range=%r, timeout_ms=%d",
        target_url,
        year_range,
        timeout_ms,
    )

    content_id = content_id_from_url(target_url)
    if not content_id:
        logger.warning("  无法从 target_url 解析 content_id: %s", target_url)
        return 0
    logger.info("  解析 content_id: %s", content_id)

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
            logger.info("  页面加载完成")

            content = page.locator(f"#{content_id}")
            content.wait_for(state="attached", timeout=10000)
            logger.info("  content 容器已就绪: #%s", content_id)

            year_val = str(year_range).strip() if year_range else "全部"
            if year_val:
                logger.info("  设置年份筛选: %s", year_val)
                options = get_year_dropdown_options(content)
                option_texts = [item["text"] for item in options if item.get("text")]
                logger.info(
                    "  year 下拉选项: %s",
                    "、".join(option_texts) if option_texts else "(空)",
                )
                set_year_dropdown(content, year_val, logger)

            logger.info("  设置每页条数为 50 并等待列表接口")
            data = set_laypage_limits_per_page(content, page, "50", timeout_ms=timeout_ms, logger=logger)
            inner = data.get("data") or {}
            pages = int(inner.get("pages", 0) or 0)
            logger.info("  API 响应: pages=%d", pages)

            context.close()
            browser.close()
            logger.info("  获取受理品种总页数完成: %d", pages)
            return pages
    except Exception as e:
        logger.error("  获取受理品种总页数失败: %s", e, exc_info=True)
        return 0
