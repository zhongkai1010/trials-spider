"""打开 CDE 突破性治疗品种公示页面，填写分页并监听接口响应。

使用 common.browser_sync 公共模块，打开页面后填写分页页码 10，
点击确定并监听 getBreakthroughCureList 响应；再按列表顺序双击行并监听详情响应。
URL: https://www.cde.org.cn/main/xxgk/listpage/da6efd086c099b7fc949121166f0130c
"""

import json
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

TARGET_URL = "https://www.cde.org.cn/main/xxgk/listpage/da6efd086c099b7fc949121166f0130c"
CONTENT_ID = "content_da6efd086c099b7fc949121166f0130c"
PAGE_TIMEOUT_MS = 60000


def active_panel(content: Locator) -> Locator:
    """获取当前展示的突破性治疗品种公示内容面板。

    Args:
        content: 列表页 content 容器定位器。

    Returns:
        当前可见的内容面板定位器。
    """
    panel = content.locator(".layui-tab-content > .layui-tab-item.layui-show")
    if panel.count() == 0:
        return content
    panel.wait_for(state="attached", timeout=10000)
    return panel


def fill_page_input(content: Locator, value: str = "10") -> None:
    """在突破性治疗品种公示分页区填写页码输入框。

    Args:
        content: 列表页 content 容器定位器。
        value: 要填写的页码字符串。
    """
    panel = active_panel(content)
    input_el = panel.locator(".layui-laypage-skip .layui-input")
    input_el.wait_for(state="attached", timeout=10000)
    input_el.fill(value)
    print(f"  已填写页码输入框: {value}")


def click_laypage_confirm(content: Locator, page: Page, timeout_ms: int = PAGE_TIMEOUT_MS) -> Dict[str, Any]:
    """点击分页确定按钮，监听 getBreakthroughCureList 响应并返回 JSON。

    Args:
        content: 列表页 content 容器定位器。
        page: Playwright 页面对象。
        timeout_ms: 等待接口响应超时时间，单位毫秒。

    Returns:
        ``getBreakthroughCureList`` 接口返回的 JSON 数据。
    """
    panel = active_panel(content)
    btn_el = panel.locator(".layui-laypage-skip .layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response("**/main/breakthrough/getBreakthroughCureList*", timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    print("  已点击分页确认按钮, 已收到 getBreakthroughCureList 响应")
    response = response_info.value
    data = response.json()
    print(f"  分页接口 HTTP 状态: {response.status}")
    return data


def close_open_layers(page: Page) -> None:
    """关闭详情弹层，避免遮挡下一行双击。

    Args:
        page: Playwright 页面对象。
    """
    close_buttons = page.locator(".layui-layer-close")
    for index in range(close_buttons.count() - 1, -1, -1):
        button = close_buttons.nth(index)
        if button.is_visible():
            button.click(force=True)
            page.wait_for_timeout(200)


def main() -> None:
    """打开突破性治疗品种公示页面，分页后双击列表行并打印详情响应。"""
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

        print("  正在加载页面并监听 getBreakthroughCureList 首次响应...")
        with page.expect_response(
            "**/main/breakthrough/getBreakthroughCureList*",
            timeout=PAGE_TIMEOUT_MS,
        ) as first_response_info:
            page.goto(TARGET_URL, timeout=browser_config.page_timeout)
        first_response = first_response_info.value
        print(f"  首次接口 HTTP 状态: {first_response.status}")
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

        print("-" * 60)
        fill_page_input(content, "10")

        print("-" * 60)
        laypage_data = click_laypage_confirm(content, page)
        inner = laypage_data.get("data") or {}
        records = inner.get("records") or []
        pages = int(inner.get("pages", 0) or 0)
        total = int(inner.get("total", 0) or 0)
        print(f"  响应 records 条数: {len(records)}, 总页数 pages: {pages}, 总条数 total: {total}")

        print("-" * 60)
        panel = active_panel(content)
        rows = panel.locator("tbody tr[ondblclick]")
        page.wait_for_timeout(500)
        row_count = rows.count()
        print(f"  页面可双击行数: {row_count}, records 条数: {len(records)}")
        if row_count != len(records):
            print("  警告: 页面 tr 数量与 records 数量不一致，将按较小值遍历")

        for index, record in enumerate(records[:row_count], 1):
            row = rows.nth(index - 1)
            row.scroll_into_view_if_needed(timeout=10000)
            with page.expect_response(
                "**/main/breakthrough/getBreakthroughInfo*",
                timeout=PAGE_TIMEOUT_MS,
            ) as response_info:
                row.dblclick(force=True)
            response = response_info.value
            detail_data = response.json()
            combined = {
                "index": index,
                "list_record": record,
                "detail_response": detail_data,
            }
            print(json.dumps(combined, ensure_ascii=False, default=str))
            close_open_layers(page)

        print("-" * 60)
        print("  按 Enter 关闭浏览器...")
        input()
        context.close()
        browser.close()
        print("  浏览器已关闭")


if __name__ == "__main__":
    print("=" * 60)
    print("  CDE 突破性治疗品种公示页面测试")
    print("=" * 60)
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n  用户中断\n")
        sys.exit(1)
