"""国家/区划代码页面解析：从 guojiadaima 表格 HTML 提取列表数据.

解析 table.table-guojiadaima 的 tbody，按列取中文简称、英文简称、ISO 2/3、数字代码、
电话区号、域名后缀、备注；可通过 flag_download_base_url 切换国旗图片来源。
提供唯一出口函数 parse_html_to_list。
"""

from typing import Any
from urllib.parse import urljoin

from selectolax.parser import HTMLParser

from apps.region.utils.download import download_image_to_base64
from apps.region.utils.html_helpers import extract_node_text
from common.log import Logger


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


def _build_flag_api_url(base_url: str, iso2: str) -> str:
    """构造国旗 API 下载地址.

    Args:
        base_url: API 根地址（如 https://flagpedia.net/download/api）。
        iso2: ISO 3166-1 alpha-2 国家代码。

    Returns:
        完整下载 URL（如 https://flagpedia.net/download/api?country=cn）。
    """
    return f"{base_url.rstrip('/')}?country={iso2.strip().lower()}"


def parse_html_to_list(
    html: str,
    web_url: str,
    logger: Logger,
    *,
    download_icon_to_base64: bool = True,
    ignore_https_errors: bool = False,
    flag_download_base_url: str | None = None,
) -> list[dict[str, Any]]:
    """解析国家代码页 HTML，返回与 region_country_code 表字段对应的字典列表。

    从 table.table-guojiadaima 的 tbody 中取数据行；跳过无 flagicon 的表头/分组行。
    当 flag_download_base_url 有值时，以 ``{base_url}?country={iso2_小写}`` 构造下载地址
    并转为 base64 写入 icon（忽略 HTML 中原有的 img src）；否则按 web_url 拼接 img src 处理。

    Args:
        html: 页面 HTML 字符串。
        web_url: 站点根 URL，用于拼接相对路径（如 https://www.guojiadaima.com/）。
        logger: 日志记录器。
        download_icon_to_base64: 是否将图标下载并转为 base64 写入 icon，默认 True。
        ignore_https_errors: 下载图片时是否跳过 HTTPS 证书校验，默认 False。
        flag_download_base_url: 国旗图片下载 API 根地址（如 https://flagpedia.net/download/api），
            有值时以此为源替代 HTML 中的 img src。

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
    rows: list[dict[str, Any]] = []
    for tr in tbody.css("tr"):
        tds = tr.css("td")
        if len(tds) < 11:
            continue
        flag_td = tds[2]
        span_flag = flag_td.css_first("span.flagicon")
        img = span_flag.css_first("img") if span_flag else None
        if img:
            img_src = (img.attributes.get("src") or "").strip()
        else:
            img_src = ""
        # 无国旗 API 时必须有 img src；使用 API 时仅需 span_flag 存在
        if not span_flag or not span_flag.css_first("img"):
            continue
        if not img_src and not flag_download_base_url:
            continue

        # region 1. 提取各字段文本
        name_zh = extract_node_text(tds[3])
        name_en = extract_node_text(tds[4])
        iso2 = extract_node_text(tds[5])
        iso3 = extract_node_text(tds[6])
        numeric_code = extract_node_text(tds[7])
        phone_code = extract_node_text(tds[8])
        domain_suffix = extract_node_text(tds[9])
        remark = extract_node_text(tds[10])
        # endregion

        # region 2. 下载图标 → base64
        if flag_download_base_url and iso2:
            icon_url = _build_flag_api_url(flag_download_base_url, iso2)
            icon_value = download_image_to_base64(icon_url, logger, verify=not ignore_https_errors)
            if icon_value is None:
                icon_value = icon_url
        elif download_icon_to_base64:
            html_icon_url = _resolve_icon_url(web_url, img_src) if img_src else ""
            if html_icon_url:
                icon_value = download_image_to_base64(html_icon_url, logger, verify=not ignore_https_errors)
                if icon_value is None:
                    icon_value = html_icon_url
            else:
                icon_value = ""
        else:
            icon_value = _resolve_icon_url(web_url, img_src) if img_src else ""
        # endregion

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
