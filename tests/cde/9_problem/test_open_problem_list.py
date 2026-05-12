"""打开 CDE 共性问题页面，按 tab 循环分页并监听接口响应。

打开页面前监听 getCommonQuestionList 首次响应；随后对「受理共性问题」、
「常见一般性技术问题」、「化学仿制药共性问题」三个 tab，按接口返回 pages
从第 1 页开始填写分页并点击确定。
URL: https://www.cde.org.cn/main/xxgk/listpage/07edef25f1e7354bfd8490baa0ce056b
"""

import sys
from pathlib import Path
from typing import Any, Dict

from playwright.sync_api import Locator, Page, sync_playwright

# 添加项目根目录到路径, 以便直接运行本文件时能找到 common 包 (未 pip install -e . 时)
_project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from common.browser import BrowserConfig, load_browser_config  # noqa: E402
from common.browser_sync import create_browser, create_browser_context, create_browser_page  # noqa: E402
from common.config import load_config  # noqa: E402

TARGET_URL = "https://www.cde.org.cn/main/xxgk/listpage/07edef25f1e7354bfd8490baa0ce056b"
CONTENT_ID = "content_07edef25f1e7354bfd8490baa0ce056b"
COMMON_QUESTION_PATTERN = "**/main/xxgk/getCommonQuestionList*"
PAGE_TIMEOUT_MS = 60000


def response_summary(data: Dict[str, Any]) -> str:
    """生成共性问题列表接口响应概要文本。

    Args:
        data: getCommonQuestionList 接口返回的 JSON 数据。

    Returns:
        包含 records 条数、pages 与 total 的概要文本。
    """
    inner = data.get("data") or {}
    records = inner.get("records") or []
    pages = int(inner.get("pages", 0) or 0)
    total = int(inner.get("total", 0) or 0)
    return f"records 条数: {len(records)}, 总页数 pages: {pages}, 总条数 total: {total}"


def pages_from_response(data: Dict[str, Any]) -> int:
    """从 getCommonQuestionList 响应中读取总页数。

    Args:
        data: getCommonQuestionList 接口返回的 JSON 数据。

    Returns:
        响应 ``data.pages`` 转换后的整数；缺失时返回 0。
    """
    inner = data.get("data") or {}
    pages = int(inner.get("pages", 0) or 0)
    return pages


def active_panel(content: Locator) -> Locator:
    """获取当前展示的共性问题 tab 面板。

    Args:
        content: 列表页 content 容器定位器。

    Returns:
        当前带 ``layui-show`` 的 tab 面板定位器。
    """
    panel = content.locator(".layui-tab-content > .layui-tab-item.layui-show")
    panel.wait_for(state="attached", timeout=10000)
    return panel


def switch_tab(content: Locator, page: Page, tab_name: str, timeout_ms: int = PAGE_TIMEOUT_MS) -> Dict[str, Any]:
    """点击指定共性问题 tab，监听 getCommonQuestionList 响应并返回 JSON。

    Args:
        content: 列表页 content 容器定位器。
        page: Playwright 页面对象。
        tab_name: 要切换的 tab 文本。
        timeout_ms: 等待接口响应超时时间，单位毫秒。

    Returns:
        ``getCommonQuestionList`` 接口返回的 JSON 数据。
    """
    tab_title = content.locator(".layui-tab-title")
    tab_title.wait_for(state="attached", timeout=10000)
    tab = tab_title.locator("li").filter(has_text=tab_name)
    tab.wait_for(state="visible", timeout=10000)
    with page.expect_response(COMMON_QUESTION_PATTERN, timeout=timeout_ms) as response_info:
        tab.click(force=True)
    response = response_info.value
    data = response.json()
    print(f"  已切换 tab: {tab_name}, HTTP 状态: {response.status}")
    print(f"  tab 响应: {response_summary(data)}")
    return data


def fill_page_input(content: Locator, page_number: int) -> None:
    """在当前共性问题 tab 分页区填写页码输入框。

    Args:
        content: 列表页 content 容器定位器。
        page_number: 要填写的页码。
    """
    panel = active_panel(content)
    input_el = panel.locator(".layui-laypage-skip .layui-input")
    input_el.wait_for(state="attached", timeout=10000)
    input_el.fill(str(page_number))
    print(f"  已填写页码输入框: {page_number}")


def click_laypage_confirm(content: Locator, page: Page, timeout_ms: int = PAGE_TIMEOUT_MS) -> Dict[str, Any]:
    """点击分页确定按钮，监听 getCommonQuestionList 响应并返回 JSON。

    Args:
        content: 列表页 content 容器定位器。
        page: Playwright 页面对象。
        timeout_ms: 等待接口响应超时时间，单位毫秒。

    Returns:
        ``getCommonQuestionList`` 接口返回的 JSON 数据。
    """
    panel = active_panel(content)
    btn_el = panel.locator(".layui-laypage-skip .layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response(COMMON_QUESTION_PATTERN, timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    response = response_info.value
    data = response.json()
    print(f"  分页接口 HTTP 状态: {response.status}")
    print(f"  分页响应: {response_summary(data)}")
    return data


def loop_pages(content: Locator, page: Page, tab_name: str, total_pages: int) -> None:
    """按页码从 1 到 total_pages 循环填写分页并点击确定。

    Args:
        content: 列表页 content 容器定位器。
        page: Playwright 页面对象。
        tab_name: 当前处理的 tab 名称。
        total_pages: 当前 tab 接口返回的总页数。
    """
    if total_pages <= 0:
        print(f"  {tab_name}: pages={total_pages}, 跳过分页循环")
        return

    print(f"  {tab_name}: 开始分页循环 1..{total_pages}")
    for page_number in range(1, total_pages + 1):
        print("-" * 60)
        print(f"  {tab_name}: 处理第 {page_number}/{total_pages} 页")
        fill_page_input(content, page_number)
        click_laypage_confirm(content, page)


def main() -> None:
    """打开共性问题页面，依次处理三个 tab 的全部分页。"""
    config_path = _project_root / "apps" / "cde" / "config.ini"
    if config_path.exists():
        config = load_config(config_path)
        browser_config = load_browser_config(config)
        browser_config.headless = False
        browser_config.page_timeout = PAGE_TIMEOUT_MS
        print(f"  已从 {config_path} 加载浏览器配置")
    else:
        browser_config = BrowserConfig(
            headless=False,
            slow_mo=100,
            page_timeout=PAGE_TIMEOUT_MS,
            viewport_width=1920,
            viewport_height=1080,
            locale="zh-CN",
            timezone="Asia/Shanghai",
        )
        print("  使用默认浏览器配置")

    print(f"  目标 URL: {TARGET_URL}")
    print("  无头模式: %s" % browser_config.headless)
    print("-" * 60)

    with sync_playwright() as playwright:
        browser = create_browser(playwright, browser_config)
        print("  浏览器实例已创建")
        context = create_browser_context(browser, browser_config)
        print("  浏览器上下文已创建")
        page = create_browser_page(context)
        print("  页面已初始化")

        print("  正在加载页面并监听 getCommonQuestionList 首次响应...")
        with page.expect_response(COMMON_QUESTION_PATTERN, timeout=PAGE_TIMEOUT_MS) as first_response_info:
            page.goto(TARGET_URL, timeout=browser_config.page_timeout)
        first_response = first_response_info.value
        first_data = first_response.json()
        print(f"  首次接口 HTTP 状态: {first_response.status}")
        print(f"  首次响应: {response_summary(first_data)}")

        page.wait_for_load_state("domcontentloaded", timeout=PAGE_TIMEOUT_MS)
        page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
        print("  页面加载完成")

        print("-" * 60)
        print(f"  页面标题: {page.title()}")
        print(f"  当前 URL: {page.url}")
        print(f"  content 容器 ID: {CONTENT_ID}")

        print("-" * 60)
        content = page.locator(f"#{CONTENT_ID}")
        content.wait_for(state="attached", timeout=10000)
        print(f"  已定位 content: #{CONTENT_ID}")

        first_tab_name = "受理共性问题"
        loop_pages(content, page, first_tab_name, pages_from_response(first_data))

        for tab_name in ("常见一般性技术问题", "化学仿制药共性问题"):
            print("-" * 60)
            tab_data = switch_tab(content, page, tab_name)
            loop_pages(content, page, tab_name, pages_from_response(tab_data))

        print("-" * 60)
        print("  按 Enter 关闭浏览器...")
        input()
        context.close()
        browser.close()
        print("  浏览器已关闭")


if __name__ == "__main__":
    print("=" * 60)
    print("  CDE 共性问题页面测试")
    print("=" * 60)
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n  用户中断\n")
        sys.exit(1)
