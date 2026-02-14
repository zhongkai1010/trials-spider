"""行政区划页面解析：从页面表格提取列表数据.

提供出口函数，返回与 regions_xzqh_mca 表字段对应的字典列表。
解析 table.info_table：跳过前 2 个 tr，按 td 的 name 取省/地/县、驻地、级别、类型、人口、面积、
区号(quHao)、邮编(youBian)、行政区划代码(quHuaDaiMa1)。
"""

import logging
from typing import Any, Dict, List

from playwright.sync_api import Page
from selectolax.parser import HTMLParser

# td name -> 表字段（单字段取文本，无编码）
_TD_NAME_TO_FIELD = {
    "shengJi": "province",
    "diJi": "prefecture",
    "xianJi": "county",
    "zhuDi": "seat",
    "xingZhengJiBie": "admin_level",
    "leiXing1": "type",
    "renKou": "population",
    "mianJi": "area",
    "quHao": "area_code",
    "youBian": "postal_code",
    "quHuaDaiMa1": "admin_division_code",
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
    """解析 HTML 中 table.info_table，跳过前 2 个 tr，返回与 regions_xzqh_mca 字段对应的字典列表。"""
    if not (html or "").strip():
        logger.info("  HTML 为空，返回空列表")
        return []
    tree = HTMLParser(html)
    table = tree.css_first("table.info_table")
    if table is None:
        logger.info("  未找到 table.info_table，返回空列表")
        return []

    tbody = table.css_first("tbody") or table
    all_tr = tbody.css("tr")
    # 前 2 个 tr：统计行 + 表头，跳过
    data_trs = all_tr[2:] if len(all_tr) > 2 else []

    result: List[Dict[str, Any]] = []
    for tr in data_trs:
        row_dict: Dict[str, Any] = {}
        for name, field in _TD_NAME_TO_FIELD.items():
            td = tr.css_first(f"td[name={name}]")
            if td is None:
                continue
            row_dict[field] = _text(td)
        if row_dict:
            result.append(row_dict)

    return result


def parse_page_to_list(page: Page, logger: logging.Logger) -> List[Dict[str, Any]]:
    """解析当前页面中的表格，返回与 regions_xzqh_mca 字段对应的字典列表。"""
    try:
        html = page.content()
    except Exception as e:
        logger.warning("  获取页面 HTML 失败: %s", e)
        return []
    return parse_html_to_list(html, logger)
