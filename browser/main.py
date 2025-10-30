import html
import re
from playwright.sync_api import Page, Playwright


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
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",  # 真实 User-Agent
        locale="zh-CN",  # 设置语言
        timezone_id="Asia/Shanghai",  # 设置时区
        permissions=["geolocation"],  # 允许地理位置（部分网站需要）
        java_script_enabled=True,  # 启用 JavaScript
        accept_downloads=True,  # 允许下载
    )

    # 在上下文中添加额外的 headers，模拟真实浏览器请求
    context.add_init_script("""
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
    """)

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
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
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


def open_new_tab(url: str = ""):
    """
    打开新标签页

    Args:
        url: 要打开的网址（可选）

    Returns:
        新标签页对象
    """
    pass


def close_tab(tab_index: int = None):
    """
    关闭标签页

    Args:
        tab_index: 要关闭的标签页索引（None 表示当前标签）
    """
    pass


def close_other_tabs():
    """
    关闭其他标签页（保留当前标签）
    """
    pass


def close_tabs_on_left():
    """
    关闭左侧标签页
    """
    pass


def close_tabs_on_right():
    """
    关闭右侧标签页
    """
    pass


def refresh_tab(tab_index: int = None):
    """
    刷新标签页

    Args:
        tab_index: 要刷新的标签页索引（None 表示当前标签）
    """
    pass


def select_tab(tab_index: int):
    """
    选择指定标签页

    Args:
        tab_index: 要选择的标签页索引
    """
    pass


def get_all_tabs():
    """
    获取所有标签页

    Returns:
        所有标签页的列表
    """
    pass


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


def extract_row_data(cells) -> dict:
    """
    从表格行中提取数据

    Args:
        cells: 单元格列表

    Returns:
        dict: 包含注册号、注册题目、机构、研究类型、注册时间的字典
    """
    processed_cells = []
    for i, cell in enumerate(cells, 1):
        # 直接提取单元格内所有文本（包括所有子元素的文本）
        cell_text = cell.text_content(timeout=3000)
        # 清理文本：去除首尾空格，处理 HTML 特殊字符
        cleaned_text = clean_text(cell_text)

        # 第三列需要拆分（按空格拆分，最后一部分是机构）
        if i == 3:
            parts = cleaned_text.split()
            if len(parts) > 1:
                # 机构是最后一部分
                institution = parts[-1]
                # 注册题目是前面的部分
                title = " ".join(parts[:-1])
                processed_cells.extend([title, institution])
            else:
                processed_cells.extend([cleaned_text, ""])
        else:
            processed_cells.append(cleaned_text)

    return {
        "registration_number": processed_cells[0],
        "research_title": processed_cells[2],
        "institution": processed_cells[3],
        "research_type": processed_cells[4],
        "registration_time": processed_cells[5],
    }


def format_output(data: dict) -> str:
    """
    格式化输出数据

    Args:
        data: 包含注册号、注册题目、机构、研究类型、注册时间的字典

    Returns:
        str: 格式化后的字符串
    """
    return f"注册号：{data['registration_number']} 注册题目：{data['research_title']} 机构：{data['institution']} 研究类型：{data['research_type']} 注册时间：{data['registration_time']}"
