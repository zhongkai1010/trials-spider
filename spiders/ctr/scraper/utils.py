"""CHICTR 数据抓取工具函数模块

提供页面加载、数据提取、格式化等工具函数。
"""

import os
import sys
import time
from typing import Callable, Dict, List, Tuple

from playwright.sync_api import Page

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from common.browser import create_browser, create_browser_context


def load_page(
    page: Page,
    page_num: int,
    base_url: str = "https://www.chictr.org.cn/searchproj.html",
) -> None:
    """
    加载指定页面的内容

    Args:
        page: Playwright 页面对象
        page_num: 页码
        base_url: 基础 URL
    """
    url = f"{base_url}?page={page_num}"
    page.goto(url)
    page.wait_for_load_state("networkidle")
    time.sleep(1)


def get_table_rows(page: Page) -> Tuple:
    """
    获取表格行元素

    Args:
        page: Playwright 页面对象

    Returns:
        tuple: (rows_element, rows_count)
    """
    table_element = page.locator(
        "body > div.pc-wrap > div > div.retrieve-box.p10 > table"
    )

    # 等待表格加载
    table_element.wait_for(state="visible", timeout=10000)

    rows_element = table_element.locator("tbody > tr")
    rows_count = rows_element.count()

    return rows_element, rows_count


def extract_row_data(cells, clean_text_func) -> dict:
    """
    从表格行中提取数据

    Args:
        cells: 单元格列表
        clean_text_func: 文本清理函数

    Returns:
        dict: 包含注册号、注册题目、机构、ID、研究类型、注册时间的字典
    """
    processed_cells = []
    for i, cell in enumerate(cells, 1):
        # 直接提取单元格内所有文本（包括所有子元素的文本）
        cell_text = cell.text_content(timeout=3000)
        # 清理文本：去除首尾空格，处理 HTML 特殊字符
        cleaned_text = clean_text_func(cell_text)

        # 第三列需要拆分（按空格拆分，最后一部分是机构），同时获取ID
        if i == 3:
            # 获取a标签的href链接并提取ID
            proj_id = ""
            try:
                a_element = cell.locator("a").first
                if a_element.count() > 0:
                    href = a_element.get_attribute("href", timeout=3000) or ""
                    # 从 showproj.html?proj=293394 中提取 293394
                    if "?proj=" in href:
                        proj_id = href.split("?proj=")[1].split("&")[0]
            except (TimeoutError, AttributeError, ValueError):
                pass

            parts = cleaned_text.split()
            if len(parts) > 1:
                # 机构是最后一部分
                institution = parts[-1]
                # 注册题目是前面的部分
                title = " ".join(parts[:-1])
                processed_cells.extend([title, institution, proj_id])
            else:
                processed_cells.extend([cleaned_text, "", proj_id])
        else:
            processed_cells.append(cleaned_text)

    return {
        "registration_number": processed_cells[1],
        "research_title": processed_cells[2],
        "institution": processed_cells[3],
        "id": processed_cells[4] if len(processed_cells) > 4 else "",
        "research_type": processed_cells[5],
        "registration_time": processed_cells[6],
    }


def format_data_insert_success(thread_id: int, registration_number: str) -> str:
    """格式化数据插入成功日志

    Args:
        thread_id: 线程ID
        registration_number: 注册号

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 新增数据成功：注册号={registration_number}"


def format_data_exists(thread_id: int, registration_number: str) -> str:
    """格式化数据已存在日志

    Args:
        thread_id: 线程ID
        registration_number: 注册号

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 数据已存在，跳过：注册号={registration_number}"


def format_data_insert_error(
    thread_id: int, registration_number: str, error: Exception
) -> str:
    """格式化数据插入失败日志

    Args:
        thread_id: 线程ID
        registration_number: 注册号
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 新增数据失败：注册号={registration_number}, 错误={error}"


def format_page_range_start(thread_id: int, start_page: int, end_page: int) -> str:
    """格式化页面范围处理开始日志

    Args:
        thread_id: 线程ID
        start_page: 起始页
        end_page: 结束页

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} 开始处理页面范围：第 {start_page} 页到第 {end_page} 页"


def format_page_start(
    thread_id: int, start_page: int, end_page: int, page_num: int
) -> str:
    """格式化单页处理开始日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        page_num: 当前页码

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} (范围: {start_page}-{end_page}) 开始处理第 {page_num} 页"


def format_page_complete(
    thread_id: int,
    start_page: int,
    end_page: int,
    page_num: int,
    success_count: int,
    error_count: int,
) -> str:
    """格式化单页处理完成日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        page_num: 当前页码
        success_count: 成功数量
        error_count: 失败数量

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} (范围: {start_page}-{end_page}) 完成第 {page_num} 页：成功={success_count}, 失败={error_count}"


def format_page_error(
    thread_id: int, start_page: int, end_page: int, page_num: int, error: Exception
) -> str:
    """格式化单页处理错误日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        page_num: 当前页码
        error: 错误对象

    Returns:
        str: 格式化后的日志消息
    """
    return f"线程 {thread_id} (范围: {start_page}-{end_page}) 处理第 {page_num} 页时出错: {error}"


def format_page_range_complete(
    thread_id: int,
    start_page: int,
    end_page: int,
    processed_count: int,
    total_success: int,
    total_error: int,
) -> str:
    """格式化页面范围处理完成日志

    Args:
        thread_id: 线程ID
        start_page: 起始页范围
        end_page: 结束页范围
        processed_count: 处理页数
        total_success: 总成功数
        total_error: 总失败数

    Returns:
        str: 格式化后的日志消息
    """
    return (
        f"线程 {thread_id} (范围: {start_page}-{end_page}) 处理完成："
        f"总页数={processed_count}, 成功={total_success}, 失败={total_error}"
    )


def process_table_rows(
    rows_element,
    rows_count: int,
    clean_text_func: Callable[[str], str],
    extract_row_data_func: Callable,
) -> List[dict]:
    """处理表格所有行

    Args:
        rows_element: 行元素定位器
        rows_count: 总行数
        clean_text_func: 文本清理函数
        extract_row_data_func: 数据提取函数

    Returns:
        List[dict]: 所有行的数据字典列表
    """
    output_data = []
    # 从第2行开始处理（跳过表头）
    for row_num in range(2, rows_count + 1):
        try:
            row_element = rows_element.nth(row_num - 1)

            # 等待行元素可见
            row_element.wait_for(state="visible", timeout=5000)

            # 获取该行的所有文本内容
            cells = row_element.locator("td").all()

            # 提取行数据
            row_data = extract_row_data_func(cells, clean_text_func)

            # 添加到输出列表
            output_data.append(row_data)

        except (TimeoutError, AttributeError, ValueError, RuntimeError):
            # 错误处理由调用方决定是否记录
            continue

    return output_data


def create_browser_context_from_config(playwright, config: Dict):
    """根据配置创建浏览器和上下文

    Args:
        playwright: Playwright 实例
        config: 配置字典（scraper 或 download 配置）

    Returns:
        tuple: (browser, context)
    """
    browser = create_browser(
        playwright,
        headless=config.get("headless", True),
        slow_mo=config.get("slow_mo", 500),
    )

    user_agent = config.get("user_agent")
    context = create_browser_context(
        browser,
        viewport_width=config.get("viewport_width", 1920),
        viewport_height=config.get("viewport_height", 1080),
        user_agent=user_agent if user_agent else None,
        locale=config.get("locale", "zh-CN"),
        timezone_id=config.get("timezone", "Asia/Shanghai"),
        permissions=config.get("permissions", ["geolocation"]),
    )

    return browser, context


def is_browser_error(error: Exception) -> bool:
    """判断异常是否是浏览器相关的错误

    Args:
        error: 异常对象

    Returns:
        bool: 如果是浏览器相关错误返回 True，否则返回 False
    """
    error_msg = str(error).lower()
    error_type = type(error).__name__

    # 检查是否是浏览器相关的异常
    return (
        any(
            keyword in error_msg
            for keyword in [
                "browser",
                "context",
                "target closed",
                "connection",
                "closed",
                "disconnected",
            ]
        )
        or "TargetClosed" in error_type
        or "BrowserContext" in error_type
    )


def recreate_browser_resources(
    playwright,
    config: Dict,
    browser,
    context,
    page,
    thread_id: int,
) -> tuple:
    """重新创建浏览器资源（浏览器、上下文、页面）

    Args:
        playwright: Playwright 实例
        config: 浏览器配置字典
        browser: 旧的浏览器对象（可能已关闭）
        context: 旧的上下文对象（可能已关闭）
        page: 旧的页面对象（可能已关闭）
        thread_id: 线程ID（用于日志）

    Returns:
        tuple: (browser, context, page) 新创建的浏览器资源
    """
    import logging

    logger = logging.getLogger(__name__)

    # 尝试关闭旧的浏览器资源
    try:
        if page:
            page.close()
    except Exception:
        pass
    try:
        if context:
            context.close()
    except Exception:
        pass
    try:
        if browser:
            browser.close()
    except Exception:
        pass

    # 重新创建浏览器、上下文和页面
    logger.info(f"线程 {thread_id} 正在重新创建浏览器资源...")
    browser, context = create_browser_context_from_config(playwright, config)

    from common.browser import create_browser_page

    page = create_browser_page(context)

    logger.info(f"线程 {thread_id} 浏览器资源重新创建成功")

    return browser, context, page


def handle_browser_error(
    error: Exception,
    playwright,
    config: Dict,
    browser,
    context,
    page,
    thread_id: int,
    page_num: int,
) -> tuple[bool, tuple]:
    """处理浏览器错误，如果检测到浏览器异常则重新创建资源

    Args:
        error: 异常对象
        playwright: Playwright 实例
        config: 浏览器配置字典
        browser: 当前的浏览器对象
        context: 当前的上下文对象
        page: 当前的页面对象
        thread_id: 线程ID
        page_num: 当前处理的页码

    Returns:
        tuple: (should_retry, (browser, context, page))
            - should_retry: 是否应该重试当前页面（True=重试，False=跳过）
            - (browser, context, page): 新的浏览器资源（如果重新创建成功）
    """
    import logging

    logger = logging.getLogger(__name__)

    if not is_browser_error(error):
        # 不是浏览器错误，返回 False 表示不重试
        return False, (browser, context, page)

    error_type = type(error).__name__
    error_msg = str(error)

    logger.warning(
        f"线程 {thread_id} 检测到浏览器异常（{error_type}）：{error_msg}，"
        f"将重新创建浏览器并从页面 {page_num} 继续处理"
    )

    try:
        # 重新创建浏览器资源（内部会检查停止标志）
        new_browser, new_context, new_page = recreate_browser_resources(
            playwright, config, browser, context, page, thread_id
        )
        logger.info(f"线程 {thread_id} 浏览器资源重新创建成功，继续处理页面 {page_num}")
        # 返回 True 表示应该重试当前页面
        return True, (new_browser, new_context, new_page)
    except SystemExit:
        # 重新创建过程中检测到停止请求，重新抛出
        raise
    except Exception as recreate_error:
        # 重新创建失败，记录错误
        logger.error(
            f"线程 {thread_id} 重新创建浏览器失败：{recreate_error}，跳过页面 {page_num}"
        )
        # 返回 False 表示不重试，跳过当前页面
        return False, (browser, context, page)


def build_result(
    thread_id: int,
    start_page: int | None = None,
    end_page: int | None = None,
    start_index: int | None = None,
    end_index: int | None = None,
    processed_count: int = 0,
    success_count: int = 0,
    error_count: int = 0,
) -> Dict:
    """构建处理结果字典

    Args:
        thread_id: 线程ID
        start_page: 起始页面（页面范围时使用）
        end_page: 结束页面（页面范围时使用）
        start_index: 起始索引（索引范围时使用）
        end_index: 结束索引（索引范围时使用）
        processed_count: 处理数量
        success_count: 成功数
        error_count: 失败数

    Returns:
        dict: 处理结果
    """
    result = {
        "thread_id": thread_id,
        "total_processed": processed_count,
        "success_count": success_count,
        "error_count": error_count,
        "status": "completed",
    }

    if start_page is not None and end_page is not None:
        result["start_page"] = start_page
        result["end_page"] = end_page
    elif start_index is not None and end_index is not None:
        result["start_index"] = start_index
        result["end_index"] = end_index

    return result
