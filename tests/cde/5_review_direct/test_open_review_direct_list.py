"""打开 CDE 审评任务公示页，切换到「直接行政审批任务公示」标签并遍历公示类型。

使用 common.browser_sync 公共模块，与 ``3_review_new/test_open_review_new_list.py`` 相同列表页链接；
首次加载监听 ``getNewTaskList``。切换到「直接行政审批任务公示」后读取 ``#splxtypeApp`` 选项，
循环设置每一项并在选择时监听 ``getApprovalList`` 接口。
"""

import sys
from pathlib import Path

from playwright.sync_api import Locator, Page, TimeoutError as PlaywrightTimeoutError, sync_playwright

# 添加项目根目录到路径, 以便直接运行本文件时能找到 common 包 (未 pip install -e . 时)
_project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from common.browser import BrowserConfig  # noqa: E402
from common.browser_sync import create_browser, create_browser_context, create_browser_page  # noqa: E402

TARGET_URL = "https://www.cde.org.cn/main/xxgk/listpage/369ac7cfeb67c6000c33f85e6f374044"
CONTENT_ID = "content_369ac7cfeb67c6000c33f85e6f374044"
NEW_TASK_LIST_API = "https://www.cde.org.cn/main/xxgk/getNewTaskList*"
GET_APPROVAL_LIST_API = "https://www.cde.org.cn/main/xxgk/getApprovalList*"
PAGE_TIMEOUT_MS = 60000


def create_test_browser_config() -> BrowserConfig:
    """创建 CDE 测试浏览器配置。

    Returns:
        写死在脚本中的浏览器配置。
    """
    browser_config = BrowserConfig(
        headless=False,
        slow_mo=100,
        page_timeout=PAGE_TIMEOUT_MS,
        viewport_width=1920,
        viewport_height=1080,
        locale="zh-CN",
        timezone="Asia/Shanghai",
    )
    return browser_config


def open_url_and_wait_new_task_list(page: Page, target_url: str) -> None:
    """打开目标链接并等待 getNewTaskList 首次响应。

    Args:
        page: Playwright 页面对象。
        target_url: 要打开的 CDE 页面链接；为空时脚本会提示先填写。

    Returns:
        None。收到并解析 ``getNewTaskList`` 响应后直接打印成功信息。
    """
    url = target_url.strip()
    if not url:
        raise ValueError("请先填写 TARGET_URL 后再运行脚本")

    print("  正在加载页面并监听 getNewTaskList 首次响应...")
    with page.expect_response(
        NEW_TASK_LIST_API,
        timeout=PAGE_TIMEOUT_MS,
    ) as first_response_info:
        page.goto(url, timeout=PAGE_TIMEOUT_MS)

    response = first_response_info.value
    response.json()
    print(f"  首次接口 HTTP 状态: {response.status}")
    print("  已收到 getNewTaskList 响应, 链接打开成功")


def switch_to_direct_approval_tab(content: Locator, page: Page) -> None:
    """在 content 内点击 layui 选项卡「直接行政审批任务公示」。

    与 ``content.html`` 中 ``ul.layui-tab-title`` 下 ``lay-id="directApproval"`` 的 ``li`` 一致。

    Args:
        content: 列表页 content 容器定位器。
        page: Playwright 页面对象。
    """
    tab_title = content.locator("div.layui-tab.layui-tab-card ul.layui-tab-title")
    tab_title.wait_for(state="attached", timeout=10000)
    direct_tab = tab_title.locator("li[lay-id='directApproval']")
    direct_tab.wait_for(state="visible", timeout=10000)
    direct_tab.click(force=True)
    print("  已切换到「直接行政审批任务公示」标签")
    page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
    # layui 切换后带 layui-show 的面板内才有 directAppSearch；原生 select 被 layui 隐藏，不能 wait visible
    direct_panel = content.locator(".layui-tab-item.layui-show .directAppSearch")
    direct_panel.wait_for(state="visible", timeout=10000)
    content.locator("select#splxtypeApp ~ .layui-form-select").wait_for(state="visible", timeout=10000)


def open_layui_select(select_form: Locator) -> None:
    """展开 layui 渲染后的下拉框。

    Args:
        select_form: 原生 select 后面的 ``.layui-form-select`` 定位器。
    """
    select_form.wait_for(state="visible", timeout=10000)
    select_form.click(force=True)

    dropdown = select_form.locator("dl.layui-anim")
    try:
        dropdown.wait_for(state="visible", timeout=1000)
    except PlaywrightTimeoutError:
        select_form.evaluate("node => node.classList.add('layui-form-selected')")
        dropdown.wait_for(state="visible", timeout=5000)


def get_splxtype_app_options(content: Locator) -> list[dict[str, str]]:
    """获取直接行政审批面板内 ``#splxtypeApp`` 公示类型下拉选项。

    Args:
        content: 列表页 content 容器定位器。

    Returns:
        下拉框中的选项列表，每项包含 value 与 text。
    """
    splx_select = content.locator("select#splxtypeApp")
    splx_select.wait_for(state="attached", timeout=10000)
    options = splx_select.locator("option").evaluate_all(
        "nodes => nodes.map(n => ({ value: n.value, text: n.textContent?.trim() || '' }))"
    )
    return options


def set_splxtype_app_option(
    content: Locator,
    page: Page,
    option: dict[str, str],
    timeout_ms: int = PAGE_TIMEOUT_MS,
) -> None:
    """通过 layui 设置 ``#splxtypeApp`` 公示类型，并在点击选项时监听 getApprovalList。

    Args:
        content: 列表页 content 容器定位器。
        page: Playwright 页面对象。
        option: 选项信息，需包含 value 与 text（与 ``dd`` 展示文案一致）。
        timeout_ms: 等待接口响应超时时间，单位毫秒。
    """
    splx_form = content.locator("select#splxtypeApp ~ .layui-form-select")
    open_layui_select(splx_form)

    option_el = splx_form.locator("dl.layui-anim dd").get_by_text(option["text"], exact=True)
    option_el.wait_for(state="visible", timeout=5000)

    print(f"  正在设置 splxtypeApp 并监听 getApprovalList: {option['text']!r}")
    with page.expect_response(GET_APPROVAL_LIST_API, timeout=timeout_ms) as response_info:
        option_el.click(force=True)

    response = response_info.value
    response.json()
    print(f"  getApprovalList HTTP 状态: {response.status}")
    print(f"  已设置公示类型: value={option['value']!r}, text={option['text']!r}")


def main() -> None:
    """打开列表页，切换标签后遍历 splxtypeApp 并监听 getApprovalList。"""
    browser_config = create_test_browser_config()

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

        open_url_and_wait_new_task_list(page, TARGET_URL)
        page.wait_for_load_state("domcontentloaded", timeout=PAGE_TIMEOUT_MS)
        page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
        print("  页面加载完成")

        print("-" * 60)
        content = page.locator(f"#{CONTENT_ID}")
        content.wait_for(state="attached", timeout=10000)
        print(f"  已定位 content: #{CONTENT_ID}")

        print("-" * 60)
        switch_to_direct_approval_tab(content, page)

        print("-" * 60)
        splx_options = get_splxtype_app_options(content)
        print("  splxtypeApp 公示类型下拉选项:")
        for opt in splx_options:
            print(f"    value={opt['value']!r}, text={opt['text']!r}")

        for opt in splx_options:
            print("-" * 60)
            set_splxtype_app_option(content, page, opt)

        print("-" * 60)
        print("  按 Enter 关闭浏览器...")
        input()
        context.close()
        browser.close()
        print("  浏览器已关闭")


if __name__ == "__main__":
    print("=" * 60)
    print("  CDE 直接行政审批任务公示（splxtypeApp + getApprovalList）测试")
    print("=" * 60)
    try:
        main()
    except ValueError as exc:
        sys.stderr.write(f"\n  {exc}\n")
        sys.exit(1)
    except KeyboardInterrupt:
        sys.stderr.write("\n  用户中断\n")
        sys.exit(1)
