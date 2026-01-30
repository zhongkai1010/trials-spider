"""CHICTR 单页处理：加载、提取、写入。"""

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Literal, Optional, Tuple, cast

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from common.browser import build_safe_url, clean_text, validate_page_number, validate_url
from database.trials import save_page_data
from utils.constants import (
    CELL_SELECTOR,
    COLUMN_3_INSTITUTION_INDEX,
    COLUMN_3_SPLIT_SEPARATOR,
    DEFAULT_EMPTY_STRING,
    DEFAULT_PAGE_LOAD_STRATEGY,
    FIELD_ID,
    FIELD_INSTITUTION,
    FIELD_REGISTRATION_NUMBER,
    FIELD_REGISTRATION_TIME,
    FIELD_RESEARCH_TITLE,
    FIELD_RESEARCH_TYPE,
    PAGE_LOAD_STATE_DOMCONTENTLOADED,
    PAGE_LOAD_STATE_LOAD,
    PAGE_LOAD_STATE_NETWORKIDLE,
    TABLE_SELECTOR,
    URL_PARAM_PAGE,
    URL_PARAM_PROJ_PREFIX,
    URL_PARAM_SEPARATOR,
)

if TYPE_CHECKING:
    from playwright.sync_api import Page

    from common.database import SQLiteClient


@dataclass
class PageProcessConfig:
    timeout_page_load: int = 10000
    timeout_table_visible: int = 10000
    timeout_row_visible: int = 5000
    timeout_cell_text: int = 3000
    timeout_element_attribute: int = 3000
    page_load_strategy: str = DEFAULT_PAGE_LOAD_STRATEGY

    @classmethod
    def from_dict(cls, config_dict: Optional[Dict[str, Any]]) -> "PageProcessConfig":
        if config_dict is None:
            return cls()
        return cls(
            timeout_page_load=config_dict.get("timeout_page_load", 10000),
            timeout_table_visible=config_dict.get("timeout_table_visible", 10000),
            timeout_row_visible=config_dict.get("timeout_row_visible", 5000),
            timeout_cell_text=config_dict.get("timeout_cell_text", 3000),
            timeout_element_attribute=config_dict.get("timeout_element_attribute", 3000),
            page_load_strategy=config_dict.get("page_load_strategy", DEFAULT_PAGE_LOAD_STRATEGY),
        )


def get_table_rows(page: "Page", timeout_table_visible: int = 10000) -> Tuple[Any, int]:
    table_element = page.locator(TABLE_SELECTOR)
    table_element.wait_for(state="visible", timeout=timeout_table_visible)
    rows_element = table_element.locator("tbody > tr")
    return rows_element, rows_element.count()


def extract_row_data(
    cells: List[Any],
    clean_text_func: Callable[[str], str],
    timeout_cell_text: int = 3000,
    timeout_element_attribute: int = 3000,
) -> Dict[str, str]:
    processed_cells = []
    for i, cell in enumerate(cells, 1):
        cell_text = cell.text_content(timeout=timeout_cell_text)
        cleaned_text = clean_text_func(cell_text or "")
        if i == 3:
            proj_id = ""
            try:
                a_element = cell.locator("a").first
                if a_element.count() > 0:
                    href = (a_element.get_attribute("href", timeout=timeout_element_attribute) or "")
                    if URL_PARAM_PROJ_PREFIX in href:
                        proj_id = href.split(URL_PARAM_PROJ_PREFIX)[1].split(URL_PARAM_SEPARATOR)[0]
            except (TimeoutError, AttributeError, ValueError):
                pass
            parts = cleaned_text.split(COLUMN_3_SPLIT_SEPARATOR)
            if len(parts) > 1:
                institution = parts[COLUMN_3_INSTITUTION_INDEX]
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
        FIELD_ID: (processed_cells[4] if len(processed_cells) > 4 else DEFAULT_EMPTY_STRING),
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
    import logging
    output_data = []
    for row_num in range(2, rows_count + 1):
        try:
            row_element = rows_element.nth(row_num - 1)
            row_element.wait_for(state="visible", timeout=timeout_row_visible)
            cells = row_element.locator(CELL_SELECTOR).all()
            output_data.append(extract_row_data_func(cells, clean_text_func))
        except (PlaywrightTimeoutError, TimeoutError, AttributeError, ValueError, RuntimeError) as e:
            log = logging.getLogger(__name__)
            if log.isEnabledFor(logging.DEBUG):
                log.debug("  处理表格行 %d 时发生异常：%s - %s", row_num, type(e).__name__, e)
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
    pages_pbar: Any = None,
) -> tuple[int, int]:
    config = PageProcessConfig.from_dict(timeout_config)
    valid, error = validate_page_number(page_num)
    if not valid:
        raise ValueError(f"页码验证失败: {error}")
    valid, error = validate_url(base_url)
    if not valid:
        raise ValueError(f"URL 验证失败: {error}")
    success, url, url_error = build_safe_url(base_url, {URL_PARAM_PAGE: page_num})
    if not success:
        raise ValueError(f"URL 构建失败: {url_error}")
    valid_strategies = [PAGE_LOAD_STATE_DOMCONTENTLOADED, PAGE_LOAD_STATE_LOAD, PAGE_LOAD_STATE_NETWORKIDLE]
    if config.page_load_strategy not in valid_strategies:
        config.page_load_strategy = DEFAULT_PAGE_LOAD_STRATEGY
    load_state: Literal["domcontentloaded", "load", "networkidle"] = cast(
        Literal["domcontentloaded", "load", "networkidle"], config.page_load_strategy
    )
    page.goto(url, timeout=config.timeout_page_load, wait_until=load_state)
    time.sleep(page_load_delay)
    table_element = page.locator(TABLE_SELECTOR)
    table_element.wait_for(state="visible", timeout=config.timeout_table_visible)
    rows_element = table_element.locator("tbody > tr")
    rows_count = rows_element.count()
    if rows_count == 0:
        raise RuntimeError(f"线程 {thread_id} 页面 {page_num} 表格存在但无数据行")
    rows_element, rows_count = get_table_rows(page, timeout_table_visible=config.timeout_table_visible)

    def extract_with_timeout(cells, cf):
        return extract_row_data(
            cells, cf,
            timeout_cell_text=config.timeout_cell_text,
            timeout_element_attribute=config.timeout_element_attribute,
        )

    row_data_list = process_table_rows(
        rows_element, rows_count, clean_text, extract_with_timeout,
        timeout_row_visible=config.timeout_row_visible,
    )
    success_count, error_count = save_page_data(row_data_list, thread_db, thread_id, use_batch=use_batch)
    return success_count, error_count
