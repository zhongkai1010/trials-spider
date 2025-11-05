"""CDE 数据抓取辅助函数模块

提供页面元素提取、文件保存、页面导航等辅助功能。
"""

import os
import sys
import time
from pathlib import Path

from playwright.sync_api import Page  # type: ignore

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))


# =============================================================================
# 日志格式化函数
# =============================================================================


def format_thread_start(thread_id: int, start_page: int, end_page: int) -> str:
    """格式化线程开始处理日志"""
    return f"线程 {thread_id} 开始处理：第 {start_page} 到 {end_page} 项"


def format_page_saved(
    thread_id: int, start_page: int, end_page: int, page_num: int, filepath: str
) -> str:
    """格式化页面保存日志"""
    return f"处理【线程 {thread_id}】【{start_page}-{end_page}】【{page_num}】 页面已保存到: {filepath}"


def format_page_error(thread_id: int, page_num: int, error: Exception) -> str:
    """格式化页面处理错误日志"""
    return f"线程 {thread_id} 处理第 {page_num} 页时出错: {error}"


def format_thread_complete(
    thread_id: int, processed_count: int, total_pages: int
) -> str:
    """格式化线程完成日志"""
    return f"线程 {thread_id} 完成：处理了 {processed_count}/{total_pages} 页"


def format_avg_pages_per_thread(total_pages: int, max_workers: int) -> str:
    """格式化平均每个线程处理页数日志"""
    return f"平均每个线程处理: {total_pages // max_workers} 页"


def format_extra_pages(total_pages: int, max_workers: int) -> str:
    """格式化多余页面分配日志"""
    return f"多余页面分配: {total_pages % max_workers} 页"


def format_task_range(thread_num: int, start: int, end: int, count: int) -> str:
    """格式化任务范围日志"""
    return f"  线程 {thread_num}: 第 {start} 到 {end} 项 (共 {count} 项)"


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
        if text is None:
            continue

        filename = text.strip()

        # 清理文件名，去除特殊字符
        filename = filename.replace("/", "-").replace("\\", "-").replace(":", "-")
        filename = filename.replace("*", "-").replace("?", "-").replace('"', "-")
        filename = filename.replace("<", "-").replace(">", "-").replace("|", "-")
        filename = filename.strip()[:100]  # 限制文件名长度

        return filename
    return ""


def save_page(
    page: Page,
    filename: str,
    save_dir: Path,
) -> str:
    """
    保存页面内容到文件

    Args:
        page: Playwright 页面对象
        filename: 文件名（不含扩展名）
        save_dir: 保存目录路径（Path 对象，已在 config.py 中处理为绝对路径）

    Returns:
        str: 保存的文件路径
    """
    # 确保保存目录存在
    save_dir.mkdir(parents=True, exist_ok=True)

    # 获取页面源码并保存
    page_content = page.content()
    filepath = save_dir / f"{filename}.html"

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(page_content)

    return str(filepath)


def navigate_to_detail_page(page: Page, target_url: str) -> Page:
    """
    访问目标网站，导航到详情页

    Args:
        page: Playwright 页面对象
        target_url: 目标网站的URL

    Returns:
        Page: 详情页页面对象
    """
    # 访问目标网站
    page.goto(target_url, wait_until="networkidle", timeout=60000)
    page.wait_for_load_state("networkidle")

    return page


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
