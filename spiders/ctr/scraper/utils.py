"""CHICTR 数据抓取工具函数模块

提供页面加载、数据提取、格式化等工具函数。
"""

import time
from typing import Tuple

from playwright.sync_api import Page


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


def get_total_count(page: Page) -> Tuple[int, int]:
    """
    获取总记录数和总页数

    Args:
        page: Playwright 页面对象

    Returns:
        tuple: (total_count, total_page)
    """
    total_count_element = page.locator("#data-total")
    text_content = total_count_element.text_content()
    if text_content is None:
        raise ValueError("无法获取总记录数，元素文本内容为空")
    total_count = int(text_content)
    total_page = total_count // 10 + 1

    return total_count, total_page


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


def format_output(data: dict) -> str:
    """
    格式化输出数据（用于日志记录）

    Args:
        data: 包含注册号、注册题目、机构、ID、研究类型、注册时间的字典

    Returns:
        str: 格式化后的字符串
    """
    proj_id = data.get("id", "")
    id_part = f" ID：{proj_id}" if proj_id else ""
    return f"注册号：{data['registration_number']} 注册题目：{data['research_title']} 机构：{data['institution']}{id_part} 研究类型：{data['research_type']} 注册时间：{data['registration_time']}"
