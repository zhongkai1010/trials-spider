"""使用 common.browser_sync 打开 BrowserScan 机器人检测页面的测试.

验证 sync_playwright + create_browser/create_browser_context/create_browser_page
能正常打开 https://www.browserscan.net/zh/bot-detection 并加载页面.
"""

import logging
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

_project_root = Path(__file__).resolve().parent.parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from common.browser import BrowserConfig  # noqa: E402
from common.browser_sync import create_browser, create_browser_context, create_browser_page  # noqa: E402

logger = logging.getLogger(__name__)

BOT_DETECTION_URL = "https://abrahamjuliot.github.io/creepjs/"
PAGE_TIMEOUT_MS = 30000


def test_browser_sync_open_bot_detection():
    """使用 browser_sync 打开机器人检测页面 (有头模式, 不关闭)."""
    config = BrowserConfig(
        headless=False,
        slow_mo=0,
        page_timeout=PAGE_TIMEOUT_MS,
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        geolocation={"latitude": 39.90872, "longitude": 116.39749},
        permissions=["geolocation"],
        os_platform="Windows NT 10.0; Win64; x64",
        browser_version="120.0.0.0",
        locale="zh-CN",
        timezone="Asia/Shanghai",
        viewport_width=1920,
        viewport_height=1080,
    )
    with sync_playwright() as playwright:
        browser = create_browser(playwright, config)
        context = create_browser_context(browser, config)
        page = create_browser_page(context)
        page.goto(BOT_DETECTION_URL, timeout=config.page_timeout)
        page.wait_for_load_state("domcontentloaded", timeout=PAGE_TIMEOUT_MS)
        page.wait_for_load_state("networkidle", timeout=PAGE_TIMEOUT_MS)
        logger.info("页面与所有连接已加载完成")
        input("按 Enter 关闭浏览器...")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    test_browser_sync_open_bot_detection()
