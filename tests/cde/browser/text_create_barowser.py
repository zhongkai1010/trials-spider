import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

from common.browser import browser_config_from_config
from common.browser_asyn import create_browser, create_browser_context, create_browser_page
from common.config import load_config


async def main():
    config_path = Path(__file__).parent.parent / "config.ini"
    config = load_config(config_path)
    browser_config = browser_config_from_config(config)

    async with async_playwright() as playwright:
        browser = await create_browser(playwright, browser_config)
        print("浏览器创建成功")
        context = await create_browser_context(browser, browser_config)
        print("浏览器上下文创建成功")
        page = await create_browser_page(context)
        print("浏览器页面创建成功")
        timeout = browser_config.page_timeout
        await page.goto("http://www.chinadrugtrials.org.cn/clinicaltrials.searchlistdetail.dhtml", timeout=timeout)
        await page.wait_for_load_state("networkidle")
        print("页面加载成功")
        elector = "#toolbar_top > div > span:nth-child(2)"
        loc = page.locator(elector).first
        if await loc.count() > 0:
            print("选择器 {elector} 对应的元素找到")
            text_content = await loc.text_content()
            print("选择器 {elector} 对应的元素文本内容: ", text_content)
        else:
            print(f"未找到选择器 {elector} 对应的元素")

        save_path = Path(__file__).parent / "saved_page.html"
        html = await page.content()
        save_path.write_text(html, encoding="utf-8")
        print(f"页面已保存至 {save_path}")


if __name__ == "__main__":
    asyncio.run(main())
