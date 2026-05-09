"""打开 CDE 中国上市药品目录页面，按回车后关闭浏览器。

使用 common.browser_sync 公共模块，打印页面相关信息到控制台。
URL: https://www.cde.org.cn/hymlj/listpage/9cd8db3b7530c6fa0c86485e563f93c7

分页区域见 ``index.html`` 中 ``#layui-table-page1`` / ``.layui-laypage``。
本脚本在整页 ``page`` 下定位，不依赖 ``#content_*`` 容器（该页无此结构）。
"""

import sys
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from playwright.sync_api import Page, sync_playwright

_project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from common.browser import BrowserConfig, load_browser_config  # noqa: E402
from common.browser_sync import create_browser, create_browser_context, create_browser_page  # noqa: E402
from common.config import load_config  # noqa: E402

TARGET_URL = "https://www.cde.org.cn/hymlj/listpage/9cd8db3b7530c6fa0c86485e563f93c7"
PAGE_TIMEOUT_MS = 60000
GET_LIST_URL_GLOB = "**/hymlj/getList*"


def pages_total_size_from_getlist(payload: Any) -> Tuple[Optional[Any], Optional[Any], Optional[Any]]:
    """从 getList JSON 中解析 ``pages`` / ``total`` / ``size``（兼容 ``data`` 嵌套一层）。"""
    cur: Any = payload
    for _ in range(4):
        if not isinstance(cur, dict):
            break
        if any(k in cur for k in ("pages", "total", "size")):
            return cur.get("pages"), cur.get("total"), cur.get("size")
        cur = cur.get("data")
    return None, None, None


def print_getlist_pages_total_size(label: str, payload: Dict[str, Any]) -> None:
    """打印 getList 响应中的 ``pages``、``total``、``size``。"""
    pages, total, size = pages_total_size_from_getlist(payload)
    print(f"  {label}: pages={pages!r}, total={total!r}, size={size!r}")


def fill_laypage_skip_input(page: Page, value: str = "10") -> None:
    """在整个页面下定位 ``.layui-laypage-skip`` 内的跳页 ``input.layui-input`` 并填写。"""
    skip_input = page.locator(".layui-laypage-skip input.layui-input").first
    skip_input.wait_for(state="attached", timeout=10000)
    skip_input.fill(value)
    print(f"  已填写跳页页码: {value}")


def click_laypage_confirm_drug(page: Page, timeout_ms: int = PAGE_TIMEOUT_MS) -> Dict[str, Any]:
    """在整个页面下点击分页条内「确定」，监听 ``/hymlj/getList`` 响应并返回 JSON。"""
    btn_el = page.locator(".layui-laypage-skip button.layui-laypage-btn").first
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response(GET_LIST_URL_GLOB, timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    print("  已点击分页确定按钮, 已收到 hymlj/getList 响应")
    response = response_info.value
    data = response.json()
    print(f"  getList HTTP 状态: {response.status}")
    return data


def main() -> None:
    """打开中国上市药品目录页面，打印信息，按回车关闭。"""
    config_path = Path(__file__).resolve().parent.parent.parent.parent / "apps" / "nmpa" / "config.ini"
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

        print("  正在加载页面（监听首包 getList）...")
        with page.expect_response(GET_LIST_URL_GLOB, timeout=browser_config.page_timeout) as first_list:
            page.goto(TARGET_URL, timeout=browser_config.page_timeout)
        first_resp = first_list.value
        first_json = first_resp.json()
        print(f"  首包 getList HTTP 状态: {first_resp.status}")
        print_getlist_pages_total_size("首包 getList", first_json)

        page.wait_for_load_state("domcontentloaded", timeout=PAGE_TIMEOUT_MS)
        page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
        print("  页面加载完成")

        title = page.title()
        url = page.url
        print("-" * 60)
        print(f"  页面标题: {title}")
        print(f"  当前 URL: {url}")

        print("-" * 60)
        print("  步骤2: 填写跳页页码为 10")
        fill_laypage_skip_input(page, "10")

        print("-" * 60)
        print("  步骤3: 点击确定并等待 getList")
        list_data = click_laypage_confirm_drug(page)
        print_getlist_pages_total_size("分页 getList", list_data)

        print("-" * 60)
        print("  按 Enter 关闭浏览器...")
        input()
        context.close()
        browser.close()
        print("  浏览器已关闭")


if __name__ == "__main__":
    print("=" * 60)
    print("  NMPA 中国上市药品目录页面（浏览器）")
    print("=" * 60)
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n  用户中断\n")
        sys.exit(1)
