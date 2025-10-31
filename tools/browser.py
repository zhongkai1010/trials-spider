"""浏览器操作工具模块

提供 Playwright 浏览器和页面的创建、管理等功能，包括浏览器上下文创建、
页面初始化、标签页管理等工具函数。
"""

import html
import re
from playwright.sync_api import Page, Playwright, BrowserContext


def create_browser_context(playwright: Playwright):
    """
    创建浏览器和上下文

    Args:
        playwright: Playwright 对象

    Returns:
        tuple: (browser, context) 浏览器和上下文对象
    """
    # 配置浏览器参数 - 模拟真实浏览器
    browser = playwright.chromium.launch(
        headless=False,  # 显示浏览器
        slow_mo=500,  # 操作延迟
        args=[
            "--disable-blink-features=AutomationControlled",  # 移除自动化标识
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--disable-setuid-sandbox",
        ],
    )

    # 创建浏览器上下文 - 模拟真实用户环境
    context = browser.new_context(
        viewport={"width": 1920, "height": 1080},  # 设置视口大小
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),  # 真实 User-Agent
        locale="zh-CN",  # 设置语言
        timezone_id="Asia/Shanghai",  # 设置时区
        permissions=["geolocation"],  # 允许地理位置（部分网站需要）
        java_script_enabled=True,  # 启用 JavaScript
        accept_downloads=True,  # 允许下载
    )

    # 在上下文中添加额外的 headers，模拟真实浏览器请求
    context.add_init_script(
        """
        // 移除 webdriver 标识
        Object.defineProperty(navigator, 'webdriver', {
            get: () => undefined
        });
        
        // 修改 navigator.plugins 长度
        Object.defineProperty(navigator, 'plugins', {
            get: () => [1, 2, 3, 4, 5]
        });
        
        // 修改 Chrome 对象
        window.chrome = {
            runtime: {}
        };
        
        // 修改 permissions
        const originalQuery = window.navigator.permissions.query;
        window.navigator.permissions.query = (parameters) => (
            parameters.name === 'notifications' ?
                Promise.resolve({ state: Notification.permission }) :
                originalQuery(parameters)
        );
    """
    )

    return browser, context


def create_browser_page(context):
    """
    初始化浏览器页面

    Args:
        context: Playwright 浏览器上下文

    Returns:
        Page: 配置好的页面对象
    """
    # 创建新页面
    page = context.new_page()

    # 设置额外的请求头
    page.set_extra_http_headers(
        {
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "image/avif,image/webp,image/apng,*/*;q=0.8"
            ),
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
        }
    )

    return page


def open_new_tab(context: BrowserContext, url: str = "") -> Page:
    """
    打开新标签页（可选带上url）并返回新页面对象
    """
    page = context.new_page()
    if url:
        page.goto(url)
    return page


def close_tab(page: Page):
    """
    关闭指定标签页。
    如果要关闭当前页，传入当前Page即可。
    """
    page.close()


def close_other_tabs(context: BrowserContext, current_page: Page):
    """
    关闭除当前Page以外的所有标签页。
    """
    for page in context.pages:
        if page != current_page:
            page.close()


def close_tabs_on_left(context: BrowserContext, current_page: Page):
    """
    关闭当前标签左侧所有标签页（顺序以 context.pages 顺序为准）。
    """
    pages = context.pages
    idx = pages.index(current_page)
    for i in range(idx):
        pages[i].close()


def close_tabs_on_right(context: BrowserContext, current_page: Page):
    """
    关闭当前标签右侧所有标签页（顺序以 context.pages 顺序为准）。
    """
    pages = context.pages
    idx = pages.index(current_page)
    for i in range(len(pages) - 1, idx, -1):
        pages[i].close()


def refresh_tab(page: Page):
    """
    刷新指定标签页。
    """
    page.reload()


def select_tab(context: BrowserContext, tab_index: int) -> Page:
    """
    聚焦指定序号的标签页（返回可操作的Page）。
    注意 Playwright 没有类似显式'选中'概念，返回Page操作即可。
    """
    return context.pages[tab_index]


def get_all_tabs(context: BrowserContext) -> list:
    """
    获取所有标签页Page的列表。
    """
    return context.pages


def get_element_by_selector(page: Page, selector: str):
    """
    根据选择器获取元素

    Args:
        page: Playwright 页面对象
        selector: 选择器

    Returns:
        ElementHandle: 元素对象
    """
    return page.locator(selector)


def clean_text(text: str) -> str:
    """
    清理文本内容：去除首尾空格，处理 HTML 特殊字符

    Args:
        text: 原始文本

    Returns:
        str: 清理后的文本
    """
    if not text:
        return ""

    # 去除首尾空格
    cleaned = text.strip()

    # 处理 HTML 特殊字符
    cleaned = html.unescape(cleaned)

    # 替换多个连续空格为单个空格
    cleaned = re.sub(r"\s+", " ", cleaned)

    return cleaned
