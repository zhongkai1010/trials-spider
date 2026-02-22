"""打开 CDE 受理品种目录页面，按回车后关闭浏览器。

使用 common.browser_sync 公共模块，打印页面相关信息到控制台。
URL: https://www.cde.org.cn/main/xxgk/listpage/9f9c74c73e0f8f56a8bfbc646055026d
"""

import sys
import time
from pathlib import Path
from typing import List

from playwright.sync_api import Locator, Page, sync_playwright

from common.browser import BrowserConfig, load_browser_config
from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.config import load_config

TARGET_URL = "https://www.cde.org.cn/main/xxgk/listpage/9f9c74c73e0f8f56a8bfbc646055026d"
CONTENT_ID = "content_9f9c74c73e0f8f56a8bfbc646055026d"
ACCEPT_VARIETY_INFO_PAGE_ID = "acceptVarietyInfoPage"
PAGE_TIMEOUT_MS = 60000
STEP_DELAY_SEC = 5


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


def click_search_button(content: Locator, page: Page, timeout: int = PAGE_TIMEOUT_MS) -> None:
    """在 content 下点击查询按钮，等待 networkidle。"""
    search_btn = content.locator('button.searchBtn[onclick*="getAcceptList"]')
    search_btn.click(force=True)
    print("  已点击查询按钮")
    page.wait_for_load_state("networkidle", timeout=timeout)
    print("  查询结果加载完成")


def get_laypage_count_text(content: Locator) -> str:
    """在 content 下 id=acceptVarietyInfoPage 内获取 class=layui-laypage-count 的文本。"""
    info_page = content.locator(f"#{ACCEPT_VARIETY_INFO_PAGE_ID}")
    count_el = info_page.locator(".layui-laypage-count")
    count_el.wait_for(state="attached", timeout=10000)
    return (count_el.text_content() or "").strip()


def fill_page_input(content: Locator, value: str = "10") -> None:
    """在 content 下 id=acceptVarietyInfoPage 内填写 class=layui-input 文本框。"""
    info_page = content.locator(f"#{ACCEPT_VARIETY_INFO_PAGE_ID}")
    input_el = info_page.locator(".layui-input")
    input_el.wait_for(state="attached", timeout=10000)
    input_el.fill(value)
    print(f"  已填写页码输入框: {value}")


def click_laypage_confirm(content: Locator) -> None:
    """在 content 下 id=acceptVarietyInfoPage 内点击 class=layui-laypage-btn 确认按钮。"""
    info_page = content.locator(f"#{ACCEPT_VARIETY_INFO_PAGE_ID}")
    btn_el = info_page.locator(".layui-laypage-btn")
    btn_el.wait_for(state="attached", timeout=10000)
    btn_el.click(force=True)
    print("  已点击分页确认按钮")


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
        print("-" * 60)

        # 在 id=content_xxx 容器内检索
        content = page.locator(f"#{CONTENT_ID}")
        content.wait_for(state="attached", timeout=10000)

        # ① 获取并打印 year 下拉选项（来自 id=year 的 option）
        options = get_year_dropdown_options(content)
        print("  id=year 下拉选项:")
        for opt in options:
            print(f"    value={opt['value']!r}, text={opt['text']!r}")
        time.sleep(STEP_DELAY_SEC)

        # ② 设置年份：点击 layui-input.layui-unselect 表单，选择「2015及以前」
        set_year_dropdown(content, "2015及以前")
        time.sleep(STEP_DELAY_SEC)

        # ③ 点击查询按钮，等待结果加载
        click_search_button(content, page)
        time.sleep(STEP_DELAY_SEC)

        # ④ 分页区：获取总条数文本
        count_text = get_laypage_count_text(content)
        print(f"  layui-laypage-count 文本: {count_text!r}")
        time.sleep(STEP_DELAY_SEC)

        # ⑤ 填写页码输入框为 10
        fill_page_input(content, "10")
        time.sleep(STEP_DELAY_SEC)

        # ⑥ 点击分页确认按钮
        click_laypage_confirm(content)
        page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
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
