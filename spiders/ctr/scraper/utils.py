"""CHICTR 数据抓取工具函数模块

提供页面加载、数据提取等工具函数。
"""

import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Literal, Optional, Tuple, TYPE_CHECKING

from playwright.sync_api import Page

if TYPE_CHECKING:
    from playwright.sync_api._generated import Locator

# 必须在导入 common 包之前添加项目根目录到 sys.path
_project_root = Path(__file__).parent.parent.parent.resolve()
sys.path.insert(0, str(_project_root))

from common.browser import clean_text
from spiders.ctr.scraper.error import log_exception_details
from spiders.ctr.scraper.constants import (
    BASE_URL,
    URL_PARAM_PAGE,
    URL_PARAM_PROJ_PREFIX,
    URL_PARAM_SEPARATOR,
    TABLE_SELECTOR,
    TABLE_ROW_SELECTOR,
    CELL_SELECTOR,
    FIELD_REGISTRATION_NUMBER,
    FIELD_RESEARCH_TITLE,
    FIELD_INSTITUTION,
    FIELD_ID,
    FIELD_RESEARCH_TYPE,
    FIELD_REGISTRATION_TIME,
    PAGE_LOAD_STATE_DOMCONTENTLOADED,
    PAGE_LOAD_STATE_LOAD,
    PAGE_LOAD_STATE_NETWORKIDLE,
    DEFAULT_PAGE_LOAD_STRATEGY,
    COLUMN_3_SPLIT_SEPARATOR,
    COLUMN_3_INSTITUTION_INDEX,
    DEFAULT_EMPTY_STRING,
    RESULT_KEY_THREAD_ID,
    RESULT_KEY_TOTAL_PROCESSED,
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_STATUS,
    RESULT_KEY_START_PAGE,
    RESULT_KEY_END_PAGE,
    RESULT_KEY_START_INDEX,
    RESULT_KEY_END_INDEX,
    RESULT_STATUS_COMPLETED,
)


def load_page(
    page: Page,
    page_num: int,
    base_url: str = BASE_URL,
    timeout_page_load: int = 30000,
    page_load_strategy: str = DEFAULT_PAGE_LOAD_STRATEGY,
) -> None:
    """
    加载指定页面的内容

    Args:
        page: Playwright 页面对象
        page_num: 页码
        base_url: 基础 URL
        timeout_page_load: 页面加载超时时间（毫秒，优化点 #1）
        page_load_strategy: 页面加载等待策略（优化点 #4）
            可选值：domcontentloaded, load, networkidle
    """
    # 优化点 #19 - 输入验证不足：验证 URL 和页码
    from common.browser import (
        validate_url,
        validate_page_number,
        build_safe_url,
    )

    # 验证页码
    valid, error = validate_page_number(page_num)
    if not valid:
        raise ValueError(f"页码验证失败: {error}")

    # 验证 base_url
    valid, error = validate_url(base_url)
    if not valid:
        raise ValueError(f"URL 验证失败: {error}")

    # 验证页面加载策略
    valid_strategies = [
        PAGE_LOAD_STATE_DOMCONTENTLOADED,
        PAGE_LOAD_STATE_LOAD,
        PAGE_LOAD_STATE_NETWORKIDLE,
    ]
    if page_load_strategy not in valid_strategies:
        page_load_strategy = DEFAULT_PAGE_LOAD_STRATEGY

    # 安全地构建 URL（防止 URL 注入）
    success, url, url_error = build_safe_url(base_url, {URL_PARAM_PAGE: page_num})
    if not success:
        raise ValueError(f"URL 构建失败: {url_error}")

    page.goto(url)
    # 优化点 #4 - 页面加载等待策略优化：使用配置的等待策略，移除固定 sleep
    # 类型转换：确保 page_load_strategy 是 Literal 类型
    load_state: Literal["domcontentloaded", "load", "networkidle"] = (
        page_load_strategy  # type: ignore[assignment]
    )
    page.wait_for_load_state(load_state, timeout=timeout_page_load)
    # 注意：不再使用固定的 time.sleep(1)，如果需要延迟，由调用方通过 SleepManager 控制


def get_table_rows(
    page: Page,
    timeout_table_visible: int = 10000,
) -> Tuple["Locator", int]:
    """
    获取表格行元素

    Args:
        page: Playwright 页面对象
        timeout_table_visible: 表格可见超时时间（毫秒，优化点 #1）

    Returns:
        tuple: (rows_element, rows_count) - 行元素定位器和行数
    """
    table_element = page.locator(TABLE_SELECTOR)

    # 等待表格加载（使用配置的超时时间，优化点 #1）
    table_element.wait_for(state="visible", timeout=timeout_table_visible)

    rows_element = table_element.locator(TABLE_ROW_SELECTOR)
    rows_count = rows_element.count()

    return rows_element, rows_count


def extract_row_data(
    cells: List["Locator"],
    clean_text_func: Callable[[str], str],
    timeout_cell_text: int = 3000,
    timeout_element_attribute: int = 3000,
) -> Dict[str, str]:
    """
    从表格行中提取数据

    Args:
        cells: 单元格定位器列表
        clean_text_func: 文本清理函数
        timeout_cell_text: 单元格文本提取超时时间（毫秒，优化点 #1）
        timeout_element_attribute: 元素属性获取超时时间（毫秒，优化点 #1）

    Returns:
        dict: 包含注册号、注册题目、机构、ID、研究类型、注册时间的字典
    """
    processed_cells = []
    for i, cell in enumerate(cells, 1):
        # 直接提取单元格内所有文本（使用配置的超时时间，优化点 #1）
        cell_text = cell.text_content(timeout=timeout_cell_text)
        # 清理文本：去除首尾空格，处理 HTML 特殊字符
        # 处理 None 情况（text_content 可能返回 None）
        cleaned_text = clean_text_func(cell_text or "")

        # 第三列需要拆分（按空格拆分，最后一部分是机构），同时获取ID
        if i == 3:
            # 获取a标签的href链接并提取ID
            proj_id = ""
            try:
                a_element = cell.locator("a").first
                if a_element.count() > 0:
                    # 获取链接属性（使用配置的超时时间，优化点 #1）
                    href = (
                        a_element.get_attribute(
                            "href", timeout=timeout_element_attribute
                        )
                        or ""
                    )
                    # 从 showproj.html?proj=293394 中提取 293394
                    if URL_PARAM_PROJ_PREFIX in href:
                        proj_id = href.split(URL_PARAM_PROJ_PREFIX)[1].split(
                            URL_PARAM_SEPARATOR
                        )[0]
            except (TimeoutError, AttributeError, ValueError):
                pass

            parts = cleaned_text.split(COLUMN_3_SPLIT_SEPARATOR)
            if len(parts) > 1:
                # 机构是最后一部分
                institution = parts[COLUMN_3_INSTITUTION_INDEX]
                # 注册题目是前面的部分
                title = COLUMN_3_SPLIT_SEPARATOR.join(parts[:-1])
                processed_cells.extend([title, institution, proj_id])
            else:
                processed_cells.extend([cleaned_text, DEFAULT_EMPTY_STRING, proj_id])
        else:
            processed_cells.append(cleaned_text)

    return {
        FIELD_REGISTRATION_NUMBER: processed_cells[1],
        FIELD_RESEARCH_TITLE: processed_cells[2],
        FIELD_INSTITUTION: processed_cells[3],
        FIELD_ID: (
            processed_cells[4] if len(processed_cells) > 4 else DEFAULT_EMPTY_STRING
        ),
        FIELD_RESEARCH_TYPE: processed_cells[5],
        FIELD_REGISTRATION_TIME: processed_cells[6],
    }


def process_table_rows(
    rows_element,
    rows_count: int,
    clean_text_func: Callable[[str], str],
    extract_row_data_func: Callable,
    timeout_row_visible: int = 5000,
) -> List[dict]:
    """处理表格所有行

    Args:
        rows_element: 行元素定位器
        rows_count: 总行数
        clean_text_func: 文本清理函数
        extract_row_data_func: 数据提取函数
        timeout_row_visible: 行元素可见超时时间（毫秒，优化点 #1）

    Returns:
        List[dict]: 所有行的数据字典列表
    """
    output_data = []
    # 从第2行开始处理（跳过表头）
    for row_num in range(2, rows_count + 1):
        try:
            row_element = rows_element.nth(row_num - 1)

            # 等待行元素可见（使用配置的超时时间，优化点 #1）
            row_element.wait_for(state="visible", timeout=timeout_row_visible)

            # 获取该行的所有文本内容
            cells = row_element.locator(CELL_SELECTOR).all()

            # 提取行数据
            row_data = extract_row_data_func(cells, clean_text_func)

            # 添加到输出列表
            output_data.append(row_data)

        except (TimeoutError, AttributeError, ValueError, RuntimeError) as row_error:
            # 优化点 #6 - 异常信息详细化：记录处理表格行时的异常
            # 注意：此函数没有 thread_id 和 logger 参数，异常信息在 DEBUG 级别记录
            # 如果需要更详细的日志，可以在调用方处理
            import logging

            logger = logging.getLogger(__name__)
            # 仅在 DEBUG 级别记录，避免日志过多
            if logger.isEnabledFor(logging.DEBUG):
                log_exception_details(
                    row_error,
                    "处理表格行",
                    thread_id=0,  # 这里没有 thread_id，使用 0
                    logger=logger,
                    level="debug",
                    additional_info={
                        "行号": row_num,
                        "说明": "处理表格行时发生异常，跳过该行",
                    },
                )
            # 错误处理由调用方决定是否记录
            continue

    return output_data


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
        RESULT_KEY_THREAD_ID: thread_id,
        RESULT_KEY_TOTAL_PROCESSED: processed_count,
        RESULT_KEY_SUCCESS_COUNT: success_count,
        RESULT_KEY_ERROR_COUNT: error_count,
        RESULT_KEY_STATUS: RESULT_STATUS_COMPLETED,
    }

    if start_page is not None and end_page is not None:
        result[RESULT_KEY_START_PAGE] = start_page
        result[RESULT_KEY_END_PAGE] = end_page
    elif start_index is not None and end_index is not None:
        result[RESULT_KEY_START_INDEX] = start_index
        result[RESULT_KEY_END_INDEX] = end_index

    return result
