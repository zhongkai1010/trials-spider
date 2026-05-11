"""使用 Playwright (Firefox) 打开 NMPA 数据查询首页 (药品分类 hash).

目标: https://www.nmpa.gov.cn/datasearch/home-index.html#category=yp
浏览器创建走 ``common.browser_firefox_sync`` (Playwright Firefox).
按 Enter 后关闭浏览器, 便于本地人工查看页面与反爬表现.
"""

import sys
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

_project_root = Path(__file__).resolve().parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from common.browser import BrowserConfig, load_browser_config  # noqa: E402
from common.browser_firefox_sync import create_browser, create_browser_context, create_browser_page  # noqa: E402
from common.config import load_config  # noqa: E402

TARGET_URL = "https://www.nmpa.gov.cn/datasearch/home-index.html#category=yp"
PAGE_TIMEOUT_MS = 120000


def main() -> None:
    """打开 NMPA 数据查询首页, 打印标题与当前 URL, 等待用户按键后退出."""
    # region 步骤1: 加载浏览器配置

    for candidate in (
        _project_root / "apps" / "cde" / "config.ini",
        _project_root / "apps" / "nmpa" / "config.ini",
    ):
        if candidate.exists():
            config = load_config(candidate)
            browser_config = load_browser_config(config)
            browser_config.headless = False
            browser_config.page_timeout = PAGE_TIMEOUT_MS
            print(f"  已从 {candidate} 加载浏览器配置")
            break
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

    # endregion

    # region 步骤2: 启动浏览器并导航

    print(f"  目标 URL: {TARGET_URL}")
    print(f"  无头模式: {browser_config.headless}")
    print("-" * 60)

    with sync_playwright() as playwright:
        browser = create_browser(playwright, browser_config)
        print("  浏览器实例已创建")
        context = create_browser_context(browser, browser_config)
        print("  浏览器上下文已创建")
        page = create_browser_page(context)
        print("  页面已初始化")

        page.goto(TARGET_URL, timeout=browser_config.page_timeout)
        page.wait_for_load_state("domcontentloaded", timeout=PAGE_TIMEOUT_MS)
        try:
            page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
        except PlaywrightTimeoutError as exc:
            print(f"  networkidle 未在超时内达成 (可忽略): {exc}")

        title = page.title()
        url = page.url
        print("-" * 60)
        print(f"  页面标题: {title}")
        print(f"  当前 URL: {url}")
        print("-" * 60)
        print("  按 Enter 关闭浏览器...")
        input()
        context.close()
        browser.close()
        print("  浏览器已关闭")

    # endregion


if __name__ == "__main__":
    print("=" * 60)
    print("  NMPA 数据查询首页 (yp 分类)")
    print("=" * 60)
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n  用户中断\n")
        sys.exit(1)
