"""使用 common.browser_sync 在有头模式下打开 CreepJS 并保存页面 HTML.

将渲染后的 DOM 写入 ``tests/common/browser/creepjs_page_snapshot.html``,
供离线查看或 diff; 终端按 **Enter** 后关闭浏览器并退出 (非 pytest 断言用例, 需显式运行脚本).
"""

import logging
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

_project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from common.browser_config import BrowserConfig  # noqa: E402
from common.browser_sync import create_browser, create_browser_context, create_browser_page  # noqa: E402

logger = logging.getLogger(__name__)

BOT_DETECTION_URL = "https://abrahamjuliot.github.io/creepjs/"
PAGE_TIMEOUT_MS = 120_000
SAVED_HTML_NAME = "creepjs_page_snapshot.html"


def test_browser_sync_open_bot_detection() -> None:
    """有头打开 CreepJS, 保存 HTML 后等待终端 Enter 再关闭浏览器."""
    _here = Path(__file__).resolve().parent
    out_path = _here / SAVED_HTML_NAME

    config = BrowserConfig(
        headless=False,
        page_timeout=PAGE_TIMEOUT_MS,
    )
    with sync_playwright() as playwright:
        browser = create_browser(playwright, config)
        try:
            context = create_browser_context(browser, config)
            page = create_browser_page(context)
            page.goto(BOT_DETECTION_URL, timeout=config.page_timeout)
            page.wait_for_load_state("domcontentloaded", timeout=PAGE_TIMEOUT_MS)
            try:
                page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
            except Exception:
                logger.warning("networkidle 超时, 仍保存当前 DOM")
            html = page.content()
            out_path.write_text(html, encoding="utf-8")
            logger.info("已保存页面 HTML ({} 字节): {}", len(html.encode("utf-8")), out_path)
        finally:
            try:
                input("按 Enter 关闭浏览器并退出...")
            except EOFError:
                pass
            browser.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    test_browser_sync_open_bot_detection()
