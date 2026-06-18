"""行政区划页面解析：从页面表格提取列表数据.

提供出口函数，返回与 region_xzqh_mca 表字段对应的字典列表。
解析 table.info_table：跳过前 2 个 tr，按 td 的 name 取省/地/县、驻地、级别、类型、人口、面积、
区号(quHao)、邮编(youBian)、行政区划代码(quHuaDaiMa1)。
"""

from typing import Any

from selectolax.parser import HTMLParser

from apps.region.utils.html_helpers import extract_node_text
from common.log import Logger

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


def parse_html_to_list(html: str, logger: Logger) -> list[dict[str, Any]]:
    """解析 HTML 中 table.info_table，跳过前 2 个 tr，返回与 region_xzqh_mca 字段对应的字典列表。"""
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

    result: list[dict[str, Any]] = []
    for tr in data_trs:
        row_dict: dict[str, Any] = {}
        for name, field in _TD_NAME_TO_FIELD.items():
            td = tr.css_first(f"td[name={name}]")
            if td is None:
                continue
            row_dict[field] = extract_node_text(td)
        if row_dict:
            result.append(row_dict)

    return result
