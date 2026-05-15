"""国家/区划代码页面解析：从 guojiadaima 表格 HTML 提取列表数据.

解析 table.table-guojiadaima 的 tbody，按列取中文简称、英文简称、ISO 2/3、数字代码、
电话区号、域名后缀、备注；span.flagicon 内 img 的 src 根据 web_url 拼接为完整 URL，
并可下载为 base64 存入 icon。提供唯一出口函数 parse_html_to_list。
"""

import logging
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

from selectolax.parser import HTMLParser

from utils.download import download_image_to_base64


def _text(node: Any) -> str:
    if node is None:
        return ""
    fn = getattr(node, "text", None)
    if callable(fn):
        t = fn(deep=True, separator=" ", strip=True)
        return (t if isinstance(t, str) else str(t or "")).strip()
    return (str(getattr(node, "text", "") or "")).strip()


def _resolve_icon_url(web_url: str, img_src: str) -> str:
    """将相对或绝对 img src 与 web_url 拼接为完整可请求 URL."""
    if not (img_src or "").strip():
        return ""
    if img_src.startswith(("http://", "https://")):
        return img_src.strip()
    base = (web_url or "").strip().rstrip("/")
    if not base:
        return img_src.strip()
    return urljoin(base + "/", img_src.strip())


def parse_html_to_list(
    html: str,
    web_url: str,
    logger: logging.Logger,
    *,
    download_icon_to_base64: bool = True,
    ignore_https_errors: bool = False,
) -> List[Dict[str, Any]]:
    """解析国家代码页 HTML，返回与 region_country_code 表字段对应的字典列表。

    从 table.table-guojiadaima 的 tbody 中取数据行；跳过无 flagicon 的表头/分组行。
    span.flagicon 内 img 的 src 会按 web_url 拼接为完整 URL；当 download_icon_to_base64
    为 True 时会将图片下载并转为 base64 写入 icon，否则 icon 为完整 URL 字符串。

    Args:
        html: 页面 HTML 字符串。
        web_url: 站点根 URL，用于拼接相对路径（如 https://www.guojiadaima.com/）。
        logger: 日志记录器。
        download_icon_to_base64: 是否将图标 URL 下载并转为 base64 写入 icon，默认 True。
        ignore_https_errors: 下载图片时是否跳过 HTTPS 证书校验，默认 False。

    Returns:
        字典列表，键为 name_zh, name_en, iso2, iso3, numeric_code, phone_code,
        domain_suffix, remark, icon。
    """
    if not (html or "").strip():
        logger.info("  HTML 为空，返回空列表")
        return []
    tree = HTMLParser(html)
    tables = tree.css("table.table-guojiadaima")
    table = None
    for t in tables:
        tbody = t.css_first("tbody")
        if tbody is None:
            continue
        first_data_tr = next((tr for tr in tbody.css("tr") if len(tr.css("td")) >= 11), None)
        if first_data_tr is not None:
            table = t
            break
    if table is None:
        logger.info("  未找到带数据行的 table.table-guojiadaima，返回空列表")
        return []

    tbody = table.css_first("tbody") or table
    rows: List[Dict[str, Any]] = []
    for tr in tbody.css("tr"):
        tds = tr.css("td")
        if len(tds) < 11:
            continue
        flag_td = tds[2]
        span_flag = flag_td.css_first("span.flagicon")
        img = span_flag.css_first("img") if span_flag else None
        if img is None:
            continue
        img_src = (img.attributes.get("src") or "").strip()
        if not img_src:
            continue
        icon_url = _resolve_icon_url(web_url, img_src)
        if download_icon_to_base64 and icon_url:
            icon_value = download_image_to_base64(icon_url, logger, verify=not ignore_https_errors)
            if icon_value is None:
                icon_value = icon_url
        else:
            icon_value = icon_url

        name_zh = _text(tds[3])
        name_en = _text(tds[4])
        iso2 = _text(tds[5])
        iso3 = _text(tds[6])
        numeric_code = _text(tds[7])
        phone_code = _text(tds[8])
        domain_suffix = _text(tds[9])
        remark = _text(tds[10])

        rows.append(
            {
                "name_zh": name_zh,
                "name_en": name_en,
                "iso2": iso2,
                "iso3": iso3,
                "numeric_code": numeric_code,
                "phone_code": phone_code,
                "domain_suffix": domain_suffix,
                "remark": remark,
                "icon": icon_value or "",
            }
        )
    return rows
