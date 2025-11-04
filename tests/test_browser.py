import os
import sys
from playwright.sync_api import sync_playwright

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from common.browser import (
    create_browser,
    create_browser_context,
    create_browser_page,
)


def main():
    print("===== 开始: Browser 测试 =====")

    with sync_playwright() as playwright:
        browser = create_browser(playwright, headless=False)

        # ============ 测试: 隐私模式（独立模式）============
        context = create_browser_context(
            browser,
            geolocation={
                "latitude": 39.9042,  # 北京纬度
                "longitude": 116.4074,  # 北京经度
                "accuracy": 100,
            },
            browser_version="121.0.0.0",
            os_platform="Windows NT 10.0; Win64; x64",
            locale="zh-CN",
        )
        page = create_browser_page(context)
        page.goto("https://bot.sannysoft.com/")
        # page.goto("https://www.nmpa.gov.cn/datasearch/home-index.html#category=yp")
        # page.goto("https://www.browserscan.net/zh/bot-detection")
        # page.goto("https://www.browserscan.net/zh")
        input("请按回车键结束测试...")
        page.close()
        context.close()
        browser.close()

        print("\n===== 完成: Browser 测试 =====")


if __name__ == "__main__":
    main()
