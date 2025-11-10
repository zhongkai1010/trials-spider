"""CHICTR 数据抓取页面处理模块

提供单个页面的处理逻辑，包括页面加载、数据提取等。
"""

import os
import sys
import time
from typing import Any, Dict, Optional, TYPE_CHECKING, Any as AnyType

if TYPE_CHECKING:
    from playwright.sync_api import BrowserContext, Page

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.browser import clean_text
from common.sqlite import SQLiteClient

from spiders.ctr.scraper.utils import (
    extract_row_data,
    get_table_rows,
    process_table_rows,
)
from spiders.ctr.scraper.log import (
    format_table_found,
)
from spiders.ctr.scraper.sleep import SleepManager
from spiders.ctr.scraper.constants import (
    URL_PARAM_PAGE,
    TABLE_SELECTOR,
    PAGE_LOAD_STATE_DOMCONTENTLOADED,
    PAGE_LOAD_STATE_LOAD,
    PAGE_LOAD_STATE_NETWORKIDLE,
    DEFAULT_PAGE_LOAD_STRATEGY,
)
from spiders.ctr.scraper.data import save_page_data

logger = logging.getLogger(__name__)


def process_single_page(
    page: "Page",
    context: "BrowserContext",
    page_num: int,
    base_url: str,
    thread_db: SQLiteClient,
    thread_id: int,
    sleep_manager: SleepManager,
    use_batch: bool = True,
    timeout_config: Optional[Dict[str, Any]] = None,
    pages_pbar: Optional[AnyType] = None,
) -> tuple[int, int]:
    """处理单个页面

    Args:
        page: Playwright 页面对象
        context: 浏览器上下文对象
        page_num: 页码
        base_url: 基础URL
        thread_db: 数据库连接
        thread_id: 线程ID
        sleep_manager: 休眠管理器，用于页面加载后的延迟
        use_batch: 是否使用批量操作（默认 True）
        timeout_config: 超时时间配置字典
        pages_pbar: 页面进度条对象（可选），用于更新数据条数进度

    Returns:
        tuple: (成功数量, 失败数量)
    """
    # 设置默认超时配置
    if timeout_config is None:
        timeout_config = {}
    timeout_page_load = timeout_config.get("timeout_page_load", 10000)
    timeout_table_visible = timeout_config.get("timeout_table_visible", 10000)
    timeout_row_visible = timeout_config.get("timeout_row_visible", 5000)
    timeout_cell_text = timeout_config.get("timeout_cell_text", 3000)
    timeout_element_attribute = timeout_config.get("timeout_element_attribute", 3000)
    # 页面加载等待策略
    page_load_strategy = timeout_config.get(
        "page_load_strategy", DEFAULT_PAGE_LOAD_STRATEGY
    )
    # 加载指定页面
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

    # 安全地构建 URL（防止 URL 注入）
    success, url, url_error = build_safe_url(base_url, {URL_PARAM_PAGE: page_num})
    if not success:
        raise ValueError(f"URL 构建失败: {url_error}")

    # 验证等待策略有效性
    valid_strategies = [
        PAGE_LOAD_STATE_DOMCONTENTLOADED,
        PAGE_LOAD_STATE_LOAD,
        PAGE_LOAD_STATE_NETWORKIDLE,
    ]
    if page_load_strategy not in valid_strategies:
        logger.warning(
            f"线程 {thread_id} 无效的页面加载策略: {page_load_strategy}，使用默认值: {DEFAULT_PAGE_LOAD_STRATEGY}"
        )
        page_load_strategy = DEFAULT_PAGE_LOAD_STRATEGY

    # 类型转换：确保 page_load_strategy 是 Literal 类型
    from typing import Literal

    load_state: Literal["domcontentloaded", "load", "networkidle"] = (
        page_load_strategy  # type: ignore[assignment]
    )

    # 导航到页面，设置超时时间（优化：显式设置超时，避免无限等待）
    page.goto(url, timeout=timeout_page_load, wait_until=load_state)
    sleep_manager.sleep_after_page_load()

    # 直接等待表格元素可见
    table_selector = TABLE_SELECTOR
    table_element = page.locator(table_selector)
    table_element.wait_for(state="visible", timeout=timeout_table_visible)

    # 检查表格是否有行
    rows_element = table_element.locator("tbody > tr")
    rows_count = rows_element.count()

    if rows_count == 0:
        raise RuntimeError(f"线程 {thread_id} 页面 {page_num} 表格存在但无数据行")

    logger.info(format_table_found(thread_id, page_num, rows_count))

    # 获取表格行
    rows_element, rows_count = get_table_rows(
        page, timeout_table_visible=timeout_table_visible
    )

    # 处理所有行，获取数据列表（传递超时配置，优化点 #1）
    # 创建带超时配置的 extract_row_data 包装函数
    def extract_row_data_with_timeout(cells, clean_text_func):
        return extract_row_data(
            cells,
            clean_text_func,
            timeout_cell_text=timeout_cell_text,
            timeout_element_attribute=timeout_element_attribute,
        )

    row_data_list = process_table_rows(
        rows_element,
        rows_count,
        clean_text,
        extract_row_data_with_timeout,
        timeout_row_visible=timeout_row_visible,
        pages_pbar=pages_pbar,
    )

    # 将本页的所有行数据写入数据库（使用批量操作优化）
    success_count, error_count = save_page_data(
        row_data_list, thread_db, thread_id, use_batch=use_batch, pages_pbar=pages_pbar
    )

    return success_count, error_count
