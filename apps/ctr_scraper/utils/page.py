"""CHICTR 数据抓取页面处理模块

提供单个页面的处理逻辑，包括页面加载、数据提取等。
"""

import os
import sys
import time
from dataclasses import dataclass
from typing import (
    Any,
    Callable,
    Dict,
    List,
    Literal,
    Optional,
    Tuple,
    TYPE_CHECKING,
    cast,
)

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

# 将项目根目录加入 sys.path，便于导入 common 包
# 使用防重复插入机制，避免多次插入
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

if TYPE_CHECKING:
    from playwright.sync_api import Page
    from tqdm import tqdm as TqdmType
    from common.sqlite import SQLiteClient

# ruff: noqa: E402
from common.browser import (
    clean_text,
    validate_url,
    validate_page_number,
    build_safe_url,
)

from utils.constants import (
    URL_PARAM_PAGE,
    TABLE_SELECTOR,
    PAGE_LOAD_STATE_DOMCONTENTLOADED,
    PAGE_LOAD_STATE_LOAD,
    PAGE_LOAD_STATE_NETWORKIDLE,
    DEFAULT_PAGE_LOAD_STRATEGY,
    CELL_SELECTOR,
    URL_PARAM_PROJ_PREFIX,
    URL_PARAM_SEPARATOR,
    COLUMN_3_SPLIT_SEPARATOR,
    COLUMN_3_INSTITUTION_INDEX,
    DEFAULT_EMPTY_STRING,
    FIELD_REGISTRATION_NUMBER,
    FIELD_RESEARCH_TITLE,
    FIELD_INSTITUTION,
    FIELD_ID,
    FIELD_RESEARCH_TYPE,
    FIELD_REGISTRATION_TIME,
)
from utils.database import save_page_data


# =============================================================================
# 配置类型定义
# =============================================================================


@dataclass
class PageProcessConfig:
    """页面处理配置对象

    封装页面处理相关的超时配置和加载策略，简化函数参数传递。
    """

    timeout_page_load: int = 10000  # 页面加载超时（毫秒）
    timeout_table_visible: int = 10000  # 表格可见超时（毫秒）
    timeout_row_visible: int = 5000  # 行可见超时（毫秒）
    timeout_cell_text: int = 3000  # 单元格文本超时（毫秒）
    timeout_element_attribute: int = 3000  # 元素属性超时（毫秒）
    page_load_strategy: str = DEFAULT_PAGE_LOAD_STRATEGY  # 页面加载策略

    @classmethod
    def from_dict(cls, config_dict: Optional[Dict[str, Any]]) -> "PageProcessConfig":
        """从配置字典创建配置对象

        Args:
            config_dict: 配置字典，如果为 None 则使用默认值

        Returns:
            PageProcessConfig: 配置对象
        """
        if config_dict is None:
            return cls()

        return cls(
            timeout_page_load=config_dict.get("timeout_page_load", 10000),
            timeout_table_visible=config_dict.get("timeout_table_visible", 10000),
            timeout_row_visible=config_dict.get("timeout_row_visible", 5000),
            timeout_cell_text=config_dict.get("timeout_cell_text", 3000),
            timeout_element_attribute=config_dict.get(
                "timeout_element_attribute", 3000
            ),
            page_load_strategy=config_dict.get(
                "page_load_strategy", DEFAULT_PAGE_LOAD_STRATEGY
            ),
        )


def get_table_rows(
    page: "Page",
    timeout_table_visible: int = 10000,
) -> Tuple[Any, int]:
    """
    获取表格行元素

    Args:
        page: Playwright 页面对象
        timeout_table_visible: 表格可见超时时间（毫秒）

    Returns:
        tuple: (rows_element, rows_count) - 行元素定位器和行数
    """
    table_element = page.locator(TABLE_SELECTOR)

    # 等待表格加载
    table_element.wait_for(state="visible", timeout=timeout_table_visible)

    rows_element = table_element.locator("tbody > tr")
    rows_count = rows_element.count()

    return rows_element, rows_count


def extract_row_data(
    cells: List[Any],
    clean_text_func: Callable[[str], str],
    timeout_cell_text: int = 3000,
    timeout_element_attribute: int = 3000,
) -> Dict[str, str]:
    """
    从表格行中提取数据

    Args:
        cells: 单元格定位器列表
        clean_text_func: 文本清理函数
        timeout_cell_text: 单元格文本提取超时时间（毫秒）
        timeout_element_attribute: 元素属性获取超时时间（毫秒）

    Returns:
        dict: 包含注册号、注册题目、机构、ID、研究类型、注册时间的字典
    """
    processed_cells = []
    for i, cell in enumerate(cells, 1):
        # 直接提取单元格内所有文本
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
                    # 获取链接属性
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
    rows_element: Any,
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
        timeout_row_visible: 行元素可见超时时间（毫秒）

    Returns:
        List[dict]: 所有行的数据字典列表
    """
    output_data = []
    # 从第2行开始处理（跳过表头）
    for row_num in range(2, rows_count + 1):
        try:
            row_element = rows_element.nth(row_num - 1)

            # 等待行元素可见
            row_element.wait_for(state="visible", timeout=timeout_row_visible)

            # 获取该行的所有文本内容
            cells = row_element.locator(CELL_SELECTOR).all()

            # 提取行数据
            row_data = extract_row_data_func(cells, clean_text_func)

            # 添加到输出列表
            output_data.append(row_data)

        except (
            PlaywrightTimeoutError,
            TimeoutError,
            AttributeError,
            ValueError,
            RuntimeError,
        ) as row_error:
            # 记录处理表格行时的异常（仅在 DEBUG 级别记录，避免日志过多）
            import logging

            logger = logging.getLogger(__name__)
            if logger.isEnabledFor(logging.DEBUG):
                logger.debug(
                    f"处理表格行 {row_num} 时发生异常：{type(row_error).__name__} - {str(row_error)}"
                )
            # 跳过该行，继续处理下一行
            continue

    return output_data


def process_single_page(
    page: "Page",
    page_num: int,
    base_url: str,
    thread_db: "SQLiteClient",
    thread_id: int,
    page_load_delay: float = 1.0,
    use_batch: bool = True,
    timeout_config: Optional[Dict[str, Any]] = None,
    pages_pbar: Optional["TqdmType"] = None,
) -> tuple[int, int]:
    """处理单个页面

    Args:
        page: Playwright 页面对象
        page_num: 页码
        base_url: 基础URL
        thread_db: 数据库连接对象
        thread_id: 线程ID
        page_load_delay: 页面加载后延迟时间（秒，默认 1.0）
        use_batch: 是否使用批量操作（默认 True）
        timeout_config: 超时时间配置字典（可选，已废弃，建议使用 PageProcessConfig）
        pages_pbar: 页面进度条对象（可选，已废弃，保留以兼容旧代码）

    Returns:
        tuple: (成功数量, 失败数量)
    """
    # 从配置字典创建配置对象
    config = PageProcessConfig.from_dict(timeout_config)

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
    if config.page_load_strategy not in valid_strategies:
        config.page_load_strategy = DEFAULT_PAGE_LOAD_STRATEGY

    # 类型转换：确保 page_load_strategy 是 Literal 类型
    # 由于已经验证了 config.page_load_strategy 在 valid_strategies 中，可以安全转换
    load_state: Literal["domcontentloaded", "load", "networkidle"] = cast(
        Literal["domcontentloaded", "load", "networkidle"], config.page_load_strategy
    )

    # 导航到页面，设置超时时间（优化：显式设置超时，避免无限等待）
    page.goto(url, timeout=config.timeout_page_load, wait_until=load_state)
    # 页面加载后延迟，等待页面完全加载
    time.sleep(page_load_delay)

    # 直接等待表格元素可见
    table_selector = TABLE_SELECTOR
    table_element = page.locator(table_selector)
    table_element.wait_for(state="visible", timeout=config.timeout_table_visible)

    # 检查表格是否有行
    rows_element = table_element.locator("tbody > tr")
    rows_count = rows_element.count()

    if rows_count == 0:
        raise RuntimeError(f"线程 {thread_id} 页面 {page_num} 表格存在但无数据行")

    # 获取表格行
    rows_element, rows_count = get_table_rows(
        page, timeout_table_visible=config.timeout_table_visible
    )

    # 处理所有行，获取数据列表
    # 创建带超时配置的 extract_row_data 包装函数
    def extract_row_data_with_timeout(cells, clean_text_func):
        return extract_row_data(
            cells,
            clean_text_func,
            timeout_cell_text=config.timeout_cell_text,
            timeout_element_attribute=config.timeout_element_attribute,
        )

    row_data_list = process_table_rows(
        rows_element,
        rows_count,
        clean_text,
        extract_row_data_with_timeout,
        timeout_row_visible=config.timeout_row_visible,
    )

    # 将本页的所有行数据写入数据库（使用批量操作优化）
    success_count, error_count = save_page_data(
        row_data_list, thread_db, thread_id, use_batch=use_batch
    )

    return success_count, error_count
