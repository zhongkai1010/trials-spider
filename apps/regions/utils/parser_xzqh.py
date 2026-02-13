"""行政区划页面解析：从页面表格提取列表数据.

提供出口函数，返回与 regions_xzqh_mca 表字段对应的字典列表。
"""

import logging
from typing import Any, Dict, List

from playwright.sync_api import Page
from selectolax.parser import HTMLParser

_HEADER_TO_FIELD = {
    "省级": "province",
    "省级编码": "province_code",
    "地级": "prefecture",
    "地级编码": "prefecture_code",
    "县级": "county",
    "县级编码": "county_code",
    "驻地": "seat",
    "行政级别": "admin_level",
    "类型": "type",
    "人口": "population",
    "面积": "area",
}


def _text(node: Any) -> str:
    if node is None:
        return ""
    fn = getattr(node, "text", None)
    if callable(fn):
        t = fn(deep=True, separator=" ", strip=True)
        return (t if isinstance(t, str) else str(t or "")).strip()
    return (str(getattr(node, "text", "") or "")).strip()


def parse_html_to_list(html: str, logger: logging.Logger) -> List[Dict[str, Any]]:
    """解析 HTML 字符串中的表格，返回与 regions_xzqh_mca 字段对应的字典列表。"""
    if not (html or "").strip():
        logger.info("  HTML 为空，返回空列表")
        return []
    tree = HTMLParser(html)
    tables = tree.css("table")
    if not tables:
        logger.info("  页面中未找到 table，返回空列表")
        return []

    result: List[Dict[str, Any]] = []
    for table in tables:
        thead = table.css_first("thead")
        tbody = table.css_first("tbody") or table
        header_cells = thead.css("th") if thead else []
        header_names = [_text(c) for c in header_cells]
        if not header_names and thead:
            header_names = [_text(c) for c in thead.css("td")]
        if not header_names:
            header_names = [
                "省级", "省级编码", "地级", "地级编码", "县级", "县级编码",
                "驻地", "行政级别", "类型", "人口", "面积",
            ]
        col_to_field = [
            _HEADER_TO_FIELD.get((h if isinstance(h, str) else str(h)).strip(), "")
            for h in header_names
        ]
        data_rows = tbody.css("tr")
        for tr in data_rows:
            cells = tr.css("td")
            if not cells:
                continue
            row_dict: Dict[str, Any] = {}
            for i, cell in enumerate(cells):
                if i < len(col_to_field) and col_to_field[i]:
                    row_dict[col_to_field[i]] = _text(cell)
            if row_dict:
                result.append(row_dict)
        if result:
            break
    return result


def parse_page_to_list(page: Page, logger: logging.Logger) -> List[Dict[str, Any]]:
    """解析当前页面中的表格，返回与 regions_xzqh_mca 字段对应的字典列表。"""
    try:
        html = page.content()
    except Exception as e:
        logger.warning("  获取页面 HTML 失败: %s", e)
        return []
    return parse_html_to_list(html, logger)
