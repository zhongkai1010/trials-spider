"""国家/区划代码页面解析：从新版 guojiadaima 表格 HTML 提取列表数据.

解析 ``table.data-table`` 的 tbody 行，按列取中文简称、英文简称、ISO 2/3、数字代码、
电话区号、域名后缀、备注；页面无内嵌 icon，按 iso2 小写拼接 flagcdn 链接。
提供唯一出口函数 ``parse_html_to_list``。
"""

from __future__ import annotations

import re
from typing import Any

from selectolax.parser import HTMLParser

from apps.region.utils.html_helpers import extract_node_text
from common.log import Logger

FLAG_CDN_URL_TEMPLATE = "https://flagcdn.com/w160/{iso2}.png"


def build_flag_icon_url(iso2: str) -> str:
    """按 ISO2 构造 flagcdn 国旗图片链接。

    Args:
        iso2: ISO 3166-1 alpha-2 国家代码。

    Returns:
        完整图片 URL；iso2 为空时返回空字符串。
    """
    code = (iso2 or "").strip().lower()
    if not code:
        return ""
    return FLAG_CDN_URL_TEMPLATE.format(iso2=code)


def _extract_cell_text(tr: Any, class_name: str) -> str:
    """从表格行中按 class 提取单元格文本。"""
    td = tr.css_first(f"td.{class_name}")
    return extract_node_text(td)


def _extract_iso_code(td: Any) -> str:
    """从 ISO 列单元格提取 code 标签或纯文本。"""
    if td is None:
        return ""
    code_node = td.css_first("code")
    if code_node is not None:
        return extract_node_text(code_node)
    return extract_node_text(td)


def _normalize_remark(text: str) -> str:
    """压缩备注中的多余空白字符。"""
    return re.sub(r"\s+", " ", (text or "").strip())


def _build_remark(tr: Any) -> str:
    """合并中文备注与英文备注。"""
    remark_zh = _normalize_remark(_extract_cell_text(tr, "col-remark"))
    remark_en = _normalize_remark(_extract_cell_text(tr, "col-enRemark"))
    parts = [part for part in (remark_zh, remark_en) if part]
    return " / ".join(parts)


def parse_html_to_list(html: str, logger: Logger) -> list[dict[str, Any]]:
    """解析国家代码页 HTML，返回与 region_country_code 表字段对应的字典列表。

    从 ``table.data-table`` 的 tbody 中取数据行；跳过无中文简称或 ISO2 的行。
    icon 字段写入 ``https://flagcdn.com/w160/{iso2}.png`` 链接，不在解析阶段下载。

    Args:
        html: 页面 HTML 字符串。
        logger: 日志记录器。

    Returns:
        字典列表，键为 name_zh, name_en, iso2, iso3, numeric_code, phone_code,
        domain_suffix, remark, icon。
    """
    if not (html or "").strip():
        logger.info("  HTML 为空，返回空列表")
        return []

    tree = HTMLParser(html)
    rows_by_iso2: dict[str, dict[str, Any]] = {}

    for table in tree.css("table.data-table"):
        tbody = table.css_first("tbody")
        if tbody is None:
            continue
        for tr in tbody.css("tr"):
            iso_tds = tr.css("td.col-iso")
            # 跳过表头或结构不完整的行
            if len(iso_tds) < 2:
                continue

            name_zh = _extract_cell_text(tr, "col-zh")
            iso2 = _extract_iso_code(iso_tds[0])
            if not name_zh or not iso2:
                continue

            iso_key = iso2.strip().upper()
            rows_by_iso2[iso_key] = {
                "name_zh": name_zh,
                "name_en": _extract_cell_text(tr, "col-en"),
                "iso2": iso2.strip().upper(),
                "iso3": _extract_iso_code(iso_tds[1]),
                "numeric_code": _extract_cell_text(tr, "col-num"),
                "phone_code": _extract_cell_text(tr, "col-code"),
                "domain_suffix": _extract_cell_text(tr, "col-domain"),
                "remark": _build_remark(tr),
                "icon": build_flag_icon_url(iso2),
            }

    rows = list(rows_by_iso2.values())
    if not rows:
        logger.info("  未找到 table.data-table 数据行，返回空列表")
    return rows
