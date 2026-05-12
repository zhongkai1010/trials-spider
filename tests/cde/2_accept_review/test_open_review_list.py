"""打开 CDE 受理品种目录页面，按回车后关闭浏览器。

使用 common.browser_sync 公共模块，打印页面相关信息到控制台。
URL: https://www.cde.org.cn/main/xxgk/listpage/9f9c74c73e0f8f56a8bfbc646055026d
"""

import sys
import time
from pathlib import Path
from typing import Any, Dict, List

from playwright.sync_api import Locator, Page, sync_playwright

# 添加项目根目录到路径, 以便直接运行本文件时能找到 common 包 (未 pip install -e . 时)
_project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from common.browser import BrowserConfig, load_browser_config  # noqa: E402
from common.browser_sync import create_browser, create_browser_context, create_browser_page  # noqa: E402
from common.config import load_config  # noqa: E402

TARGET_URL = "https://www.cde.org.cn/main/xxgk/listpage/9f9c74c73e0f8f56a8bfbc646055026d"
CONTENT_ID = "content_9f9c74c73e0f8f56a8bfbc646055026d"
PAGE_TIMEOUT_MS = 60000
STEP_DELAY_SEC = 2


def switch_to_review(
    content: Locator,
    page: Page,
) -> None:
    """在 content 下点击 layui 选项卡「在审品种目录浏览」, 与 content.html 中 ul.layui-tab-title 结构一致。"""
    # <ul class="layui-tab-title"><li class="layui-this">受理品种目录浏览</li><li>在审品种目录浏览</li></ul>
    tab_title = content.locator("div.layui-tab.layui-tab-card ul.layui-tab-title")
    tab_title.wait_for(state="attached", timeout=10000)
    review_tab = tab_title.locator("li").filter(has_text="在审品种目录浏览")
    review_tab.wait_for(state="visible", timeout=10000)
    review_tab.click(force=True)
    print("  已切换到在审品种目录浏览")
    page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
    print("  在审品种目录页面加载完成")


def get_year_dropdown_options(content: Locator) -> List[dict]:
    """在 content 下获取 id=year 下拉选项，返回 [{value, text}, ...]。"""
    year_select = content.locator("#year")
    year_select.wait_for(state="attached", timeout=10000)
    return year_select.locator("option").evaluate_all(
        "nodes => nodes.map(n => ({ value: n.value, text: n.textContent?.trim() || '' }))"
    )


def set_year_dropdown(content: Locator, value: str) -> None:
    """在 content 下设置年份。模拟点击：先点击下拉框展开，再点击 dl 下对应 dd 选项。"""
    year_form = content.locator("select#year ~ .layui-form-select")
    year_input = year_form.locator(".layui-input.layui-unselect")
    year_input.wait_for(state="attached", timeout=10000)
    year_input.click(force=True)
    option = year_form.locator("dl.layui-anim dd").get_by_text(value, exact=True)
    option.wait_for(state="visible", timeout=5000)
    option.click(force=True)
    print(f"  已设置 year 为: {value}")


def click_search_button(content: Locator, page: Page, timeout_ms: int = PAGE_TIMEOUT_MS) -> Dict[str, Any]:
    """在当前在审面板内点击查询, 监听 getMenuListHc 响应并返回 JSON (与 page.click_laypage_confirm 同模式)。"""

    search_btn = content.locator('button.searchBtn[onclick*="getAcceptList"]')
    search_btn.wait_for(state="attached", timeout=50000)
    with page.expect_response("**/main/xxgk/getMenuListHc*", timeout=timeout_ms) as response_info:
        search_btn.click(force=True)
    print("  已点击在审查询按钮, 已收到 getMenuListHc 响应")
    response = response_info.value
    data = response.json()
    print(f"  查询接口 HTTP 状态: {response.status}")
    return data


def fill_page_input(content: Locator, value: str = "10") -> None:
    """在 content 下 id=acceptVarietyInfoPage 内填写分页「到第 N 页」input (见 content.html .layui-laypage-skip)。"""
    info_page = content.locator("#acceptVarietyInfoPage")
    input_el = info_page.locator(".layui-laypage-skip input")
    input_el.wait_for(state="attached", timeout=10000)
    input_el.fill(value)
    print(f"  已填写页码输入框: {value}")


def click_laypage_confirm(content: Locator, page: Page, timeout_ms: int = PAGE_TIMEOUT_MS) -> Dict[str, Any]:
    """在当前在审面板内点击分页确定, 监听 getMenuListHc 响应并返回 JSON (与 click_search_button 同模式)。"""
    btn_el = content.locator(".layui-laypage-skip .layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=50000)
    with page.expect_response("**/main/xxgk/getMenuListHc*", timeout=timeout_ms) as response_info:
        btn_el.click(force=True)
    print("  已点击分页确认按钮, 已收到 getMenuListHc 响应")
    response = response_info.value
    data = response.json()
    print(f"  分页接口 HTTP 状态: {response.status}")
    return data


def main() -> None:
    """打开受理品种目录页面，打印信息，按回车关闭。"""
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

        page.goto(TARGET_URL, timeout=browser_config.page_timeout)
        print("  正在加载页面...")
        page.wait_for_load_state("domcontentloaded", timeout=PAGE_TIMEOUT_MS)
        page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
        print("  页面加载完成")

        title = page.title()
        url = page.url
        print("-" * 60)
        print(f"  页面标题: {title}")
        print(f"  当前 URL: {url}")

        # 在 id=content_xxx 容器内检索
        print("-" * 60)
        content = page.locator(f"#{CONTENT_ID}")
        content.wait_for(state="attached", timeout=10000)

        # 切换到在审品种目录浏览选项卡
        print("-" * 60)
        switch_to_review(content, page)
        print("  等待 5 秒...")
        time.sleep(STEP_DELAY_SEC)

        # 获取并打印 year 下拉选项（来自 id=year 的 option）
        print("-" * 60)
        options = get_year_dropdown_options(content)
        print("  下拉选项（年份）:")
        for opt in options:
            print(f"    value={opt['value']!r}, text={opt['text']!r}")
        print("  等待 5 秒...")
        time.sleep(STEP_DELAY_SEC)

        # 设置年份：点击 layui-input.layui-unselect 表单，选择「2015及以前」
        print("-" * 60)
        set_year_dropdown(content, "全部")
        print("  等待 5 秒...")
        time.sleep(STEP_DELAY_SEC)

        # 点击查询按钮, 等待 getMenuListHc 响应
        print("-" * 60)
        search_data = click_search_button(content, page)
        inner = search_data.get("data") or {}
        records = inner.get("records") or []
        pages = int(inner.get("pages", 0) or 0)
        print(f"  响应 records 条数: {len(records)}, 总页数 pages: {pages}")
        print("  等待 5 秒...")
        time.sleep(STEP_DELAY_SEC)

        # 填写页码输入框为 10
        print("-" * 60)
        fill_page_input(content, "2")
        print("  等待 5 秒...")
        time.sleep(STEP_DELAY_SEC)

        # 点击分页确定, 等待 getMenuListHc 响应
        print("-" * 60)
        laypage_data = click_laypage_confirm(content, page)
        inner = laypage_data.get("data") or {}
        records = inner.get("records") or []
        pages = int(inner.get("pages", 0) or 0)
        print(f"  响应 records 条数: {len(records)}, 总页数 pages: {pages}")
        print("  等待 5 秒...")
        time.sleep(STEP_DELAY_SEC)

        print("-" * 60)
        print("  按 Enter 关闭浏览器...")
        input()
        context.close()
        browser.close()
        print("  浏览器已关闭")


if __name__ == "__main__":
    print("=" * 60)
    print("  NMPA 受理品种目录页面测试")
    print("=" * 60)
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n  用户中断\n")
        sys.exit(1)
