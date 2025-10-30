from playwright.sync_api import Page, Playwright
from typing import Tuple
import time
import random
import os
import re


def get_filename(page: Page) -> str:
    """
    获取并格式化文件名

    Args:
        page: Playwright 页面对象

    Returns:
        str: 格式化后的文件名，已去除特殊字符
    """
    all_elements = page.locator(
        "#collapseTwo > div > table:nth-child(2) > tbody > tr:nth-child(1) > td"
    ).all()

    for elem in all_elements:
        text = elem.text_content()
        filename = text.strip()

        # 清理文件名，去除特殊字符
        filename = filename.replace("/", "-").replace("\\", "-").replace(":", "-")
        filename = filename.replace("*", "-").replace("?", "-").replace('"', "-")
        filename = filename.replace("<", "-").replace(">", "-").replace("|", "-")
        filename = filename.strip()[:100]  # 限制文件名长度

        return filename
    return ""


def get_status_text(page: Page) -> str:
    """
    获取状态文本

    Args:
        page: Playwright 页面对象

    Returns:
        str: 格式化的状态文本，如 "第 1 个试验/共 32131 个试验"
    """
    toolbar_selector = "#toolbar_top > div"
    toolbar_elements = page.locator(toolbar_selector).all()

    for elem in toolbar_elements:
        text = elem.text_content()
        # 清理文本：去除首尾空白和HTML特殊字符
        if text:
            text = text.strip()
            # 替换HTML非断行空格等特殊字符
            text = re.sub(r"[\u00A0\u2000-\u200F]", " ", text)  # 替换各种空白字符
            text = re.sub(r"\s+", " ", text)  # 多个空白字符替换为单个空格
            text = text.strip()  # 再次去除首尾空白

            # 提取数字信息：例如从"目前是第 1 个试验/共 32131 个试验 下一个试验"中提取
            # 匹配"第 X 个试验/共 Y 个试验"的模式
            match = re.search(r"第\s*(\d+)\s*个试验[^\d]*共\s*(\d+)\s*个试验", text)
            if match:
                current_num = match.group(1)
                total_num = match.group(2)
                status_text = f"第 {current_num} 个试验/共 {total_num} 个试验"
                return status_text
    return ""


def parse_numbers(status_text: str) -> Tuple[int, int]:
    """
    从状态文本中提取当前数字和总数字

    Args:
        status_text: 状态文本，如 "第 1 个试验/共 32131 个试验"

    Returns:
        Tuple[int, int]: (current_num, total_num) 元组，当前试验序号和总试验数
    """
    if not status_text:
        return 0, 0

    match = re.search(r"第\s*(\d+)\s*个试验[^\d]*共\s*(\d+)\s*个试验", status_text)
    if match:
        current_num = int(match.group(1))
        total_num = int(match.group(2))
        return current_num, total_num
    return 0, 0


def save_page(
    page: Page,
    filename: str,
    status_text: str,
    thread_id: int = None,
    current_index: int = None,
    total_count: int = None,
) -> str:
    """
    保存页面内容到文件

    Args:
        page: Playwright 页面对象
        filename: 文件名（不含扩展名）
        status_text: 状态文本
        thread_id: 线程ID
        current_index: 当前索引
        total_count: 总数

    Returns:
        str: 保存的文件路径
    """
    # 创建 files 目录（如果不存在）
    os.makedirs("files", exist_ok=True)

    # 获取页面源码并保存
    page_content = page.content()
    filepath = os.path.join("files", f"{filename}.html")

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(page_content)

    # 打印状态信息和文件路径
    if thread_id and current_index and total_count:
        print(
            f"线程 {thread_id} 处理到第 {current_index} 个，共 {total_count} 个，页面已保存到: {filepath}"
        )
    else:
        print(f"{status_text}，页面已保存到: {filepath}")

    return filepath


def init_browser(context) -> Page:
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


def navigate_to_detail_page(page: Page) -> Page:
    """
    访问网站，点击搜索按钮，然后点击第一行第二列的链接，跳转到详情页

    Args:
        page: Playwright 页面对象

    Returns:
        Page: 详情页页面对象
    """
    # 访问网站
    page.goto("http://www.chinadrugtrials.org.cn/index.html", wait_until="networkidle")
    page.wait_for_load_state("networkidle")
    time.sleep(random.uniform(1, 2))

    # 使用 XPath 定位元素并点击
    elements = page.locator(
        'xpath=//*[@id="block12"]/div/div/form/div/div[1]/span/button'
    )
    elements.first.wait_for(state="visible", timeout=5000)
    elements.first.click()
    page.wait_for_load_state("networkidle")
    page.wait_for_load_state("networkidle")
    time.sleep(1)

    # 点击该行的第2个td中的链接
    tbody = page.locator(
        "xpath=/html/body/main/div[2]/div/div/div/div/div[5]/table/tbody"
    )
    rows = tbody.locator("tr")
    row = rows.nth(1)
    cells = row.locator("td")
    second_td = cells.nth(1)
    link = second_td.locator("a").first

    # 等待新页面打开（链接使用 target="_blank"）
    with page.context.expect_page() as new_page_info:
        link.click()

    new_page = new_page_info.value

    # 等待新页面加载完成
    new_page.wait_for_load_state("networkidle")
    time.sleep(2)  # 增加等待时间

    return new_page


def go_to_next_trial(page: Page, page_num: int) -> None:
    """
    跳转到指定的试验页面

    Args:
        page: Playwright 页面对象
        page_num: 目标页面序号
    """
    # 等待 gotopage 函数加载完成
    max_retries = 10
    for retry in range(max_retries):
        try:
            # 检查 gotopage 函数是否存在
            result = page.evaluate("typeof gotopage !== 'undefined'")
            if result:
                # 执行 gotopage(page_num) 脚本
                page.evaluate(f"gotopage({page_num})")
                break
            else:
                if retry < max_retries - 1:
                    time.sleep(0.5)  # 等待0.5秒后重试
                else:
                    raise Exception("gotopage 函数未在页面上找到")
        except Exception as e:
            if retry < max_retries - 1:
                print(f"尝试 {retry + 1}/{max_retries}: {e}, 等待后重试...")
                time.sleep(0.5)
            else:
                raise Exception(f"无法调用 gotopage({page_num}): {e}")

    # 等待页面加载完成
    page.wait_for_load_state("networkidle")
    time.sleep(1)
