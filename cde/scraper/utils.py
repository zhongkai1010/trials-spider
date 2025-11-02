"""CDE 数据抓取辅助函数模块

提供页面元素提取、文件保存、页面导航等辅助功能。
"""

import os
import random
import re
import sys
import time
from pathlib import Path
from typing import Optional

from playwright.sync_api import Page  # type: ignore

# 必须在导入 tools 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))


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
            match = re.search(r"第\s*(\d+)\s*个试验\D*共\s*(\d+)\s*个试验", text)
            if match:
                current_num = match.group(1)
                total_num = match.group(2)
                status_text = f"第 {current_num} 个试验/共 {total_num} 个试验"
                return status_text
    return ""


def save_page(
    page: Page,
    filename: str,
    status_text: str,
    save_dir: str,
    thread_id: Optional[int] = None,
    current_index: Optional[int] = None,
    total_count: Optional[int] = None,
) -> str:
    """
    保存页面内容到文件

    Args:
        page: Playwright 页面对象
        filename: 文件名（不含扩展名）
        status_text: 状态文本
        save_dir: 保存目录路径（相对路径或绝对路径）
        thread_id: 线程ID
        current_index: 当前索引
        total_count: 总数

    Returns:
        str: 保存的文件路径
    """
    # 确保保存目录存在
    save_path = Path(save_dir)
    save_path.mkdir(parents=True, exist_ok=True)

    # 获取页面源码并保存
    page_content = page.content()
    filepath = save_path / f"{filename}.html"

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(page_content)

    # 打印状态信息和文件路径
    if thread_id is not None and current_index is not None and total_count is not None:
        print(
            f"线程 {thread_id} 处理到第 {current_index} 个，共 {total_count} 个，"
            f"页面已保存到: {filepath}"
        )
    else:
        print(f"{status_text}，页面已保存到: {filepath}")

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

