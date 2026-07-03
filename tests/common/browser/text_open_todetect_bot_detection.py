"""使用 common.browser_sync 在有头模式下打开 ToDetect 机器人检测页.

目标: https://www.todetect.cn/bot-detection/
可选将渲染后 DOM 写入 ``tests/common/browser/todetect_page_snapshot.html``;
终端按 **Enter** 后关闭浏览器 (非 pytest 断言用例, 需 ``python`` 显式运行).
"""

import argparse
import logging
import sys
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

_project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from common.browser_config import BrowserConfig  # noqa: E402
from common.browser_sync import create_browser, create_browser_context, create_browser_page  # noqa: E402

logger = logging.getLogger(__name__)

TODETECT_URL = "https://www.todetect.cn/bot-detection/"
PAGE_TIMEOUT_MS = 120_000
SNAPSHOT_NAME = "todetect_page_snapshot.html"


def main() -> None:
    """有头打开 ToDetect, 可选保存 HTML, 等待终端 Enter 后关闭浏览器."""
    parser = argparse.ArgumentParser(description="打开 ToDetect 机器人检测页 (Playwright + browser_sync).")
    parser.add_argument(
        "--save-html",
        action="store_true",
        help=f"将当前页面 DOM 保存为同目录下的 {SNAPSHOT_NAME}",
    )
    args = parser.parse_args()

    _here = Path(__file__).resolve().parent
    out_path = _here / SNAPSHOT_NAME

    config = BrowserConfig(
        headless=False,
        page_timeout=PAGE_TIMEOUT_MS,
    )
    print(f"  目标 URL: {TODETECT_URL}")
    print(f"  无头模式: {config.headless}")
    print("-" * 60)

    with sync_playwright() as playwright:
        browser = create_browser(playwright, config)
        try:
            context = create_browser_context(browser, config)
            page = create_browser_page(context)
            page.goto(TODETECT_URL, timeout=config.page_timeout)
            page.wait_for_load_state("domcontentloaded", timeout=PAGE_TIMEOUT_MS)
            try:
                page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
            except PlaywrightTimeoutError:
                logger.warning("networkidle 超时, 仍继续")

            title = page.title()
            url = page.url
            print("-" * 60)
            print(f"  页面标题: {title}")
            print(f"  当前 URL: {url}")
            print("-" * 60)

            if args.save_html:
                html = page.content()
                out_path.write_text(html, encoding="utf-8")
                logger.info("已保存页面 HTML ({} 字节): {}", len(html.encode("utf-8")), out_path)
                print(f"  已保存 HTML: {out_path}")

            try:
                input("按 Enter 关闭浏览器并退出...")
            except EOFError:
                pass
        finally:
            browser.close()
            print("  浏览器已关闭")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    print("=" * 60)
    print("  ToDetect 机器人检测 (browser_sync)")
    print("=" * 60)
    try:
        main()
    except KeyboardInterrupt:
        sys.stderr.write("\n  用户中断\n")
        sys.exit(1)
