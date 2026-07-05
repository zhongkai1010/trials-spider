"""HTML 处理工具模块

提供 HTML 内容检查和验证功能，以及 HTML 解析功能。
"""

import json
import re
from typing import Union

from selectolax.parser import HTMLParser, Node


def has_html_tags(content: str) -> bool:
    """检查内容是否包含 HTML 标签

    Args:
        content: 响应内容字符串

    Returns:
        bool: 如果包含 HTML 标签返回 True，否则返回 False
    """
    if not content or not content.strip():
        return False

    # 使用正则表达式检查是否包含 HTML 标签
    # 匹配常见的 HTML 标签，如 <html>, <body>, <div>, <p>, <span>, <table> 等
    html_tag_pattern = re.compile(r"<[a-zA-Z][a-zA-Z0-9]*[^>]*>", re.IGNORECASE | re.MULTILINE)
    return bool(html_tag_pattern.search(content))


def _get_field_value_by_label(tree: Union[HTMLParser, Node], label_text: str) -> str:
    """根据标签文本获取对应的字段值

    Args:
        tree: HTMLParser 或 Node 对象
        label_text: 标签文本（如"备案号："、"机构名称："等）

    Returns:
        str: 字段值，如果未找到返回空字符串
    """
    # 查找所有 form-group
    form_groups = tree.css(".form-group")
    for form_group in form_groups:
        # 查找 form-group 中的 label
        label = form_group.css_first("label")
        if label and label_text in label.text(strip=True):
            # 找到对应的 textlabel
            textlabel = form_group.css_first(".textlabel")
            if textlabel:
                # 清理文本，移除多余的空白字符
                value = textlabel.text(strip=True)
                # 移除 "(变更)" 等后缀
                value = re.sub(r"\s*\(变更\)\s*", "", value).strip()
                return value
    return ""


_CANCELLED_WITH_DATE_RE = re.compile(r"取消备案[（(]([^）)]+)[）)]")


def _normalize_cancel_date_text(text: str) -> str:
    """将括号内日期文本规范为 ``YYYY-MM-DD`` 形式。"""
    normalized = (text or "").strip()
    for sep in ("/", "."):
        normalized = normalized.replace(sep, "-")
    return normalized


def _normalize_registration_status_fields(
    raw_status: str,
    cancellation_registration_time: str = "",
) -> tuple[str, str]:
    """将页面备案状态文本映射为库内编码，并提取嵌入的取消备案日期。

    - 含「已备案」→ ``registration_status`` 为 ``8``
    - 含「取消备案」→ ``registration_status`` 为 ``9``
    - 「取消备案（2024-09-24）」类格式 → 状态为 ``9``，日期写入 ``cancellation_registration_time``

    Args:
        raw_status: 页面「备案状态」原始文本。
        cancellation_registration_time: 页面「取消备案时间」原始文本。

    Returns:
        规范化后的 ``(registration_status, cancellation_registration_time)``。
    """
    status = (raw_status or "").strip()
    cancel_time = (cancellation_registration_time or "").strip()

    if status in ("8", "9"):
        return status, cancel_time
    if not status:
        return "", cancel_time

    match = _CANCELLED_WITH_DATE_RE.search(status)
    if match and not cancel_time:
        cancel_time = _normalize_cancel_date_text(match.group(1))
    if "取消备案" in status:
        return "9", cancel_time
    if "已备案" in status:
        return "8", cancel_time
    return status, cancel_time


def parse_drug_from_html(html_content: str) -> dict[str, str]:
    """从 HTML 内容中解析药物临床试验机构备案数据

    Args:
        html_content: HTML 内容字符串

    Returns:
        Dict[str, str]: 解析出的数据字典，键名对应数据库字段名
    """
    tree = HTMLParser(html_content)

    # 解析机构基本信息（在 tabContent1 中）
    tab_content1 = tree.css_first("#tabContent1")
    if not tab_content1:
        return {}

    parsed_data: dict[str, str] = {}

    # 提取各个字段
    parsed_data["institution_name"] = _get_field_value_by_label(tab_content1, "机构名称：")
    parsed_data["institution_level"] = _get_field_value_by_label(tab_content1, "机构级别：")
    parsed_data["address"] = _get_field_value_by_label(tab_content1, "地址：")
    parsed_data["other_address"] = _get_field_value_by_label(tab_content1, "其他机构地址：")
    parsed_data["contact_person"] = _get_field_value_by_label(tab_content1, "联系人：")
    parsed_data["contact_info"] = _get_field_value_by_label(tab_content1, "联系方式：")
    parsed_data["first_registration_time"] = _get_field_value_by_label(tab_content1, "备案时间（首次）：")
    parsed_data["registration_time"] = _get_field_value_by_label(tab_content1, "备案时间：")
    raw_registration_status = _get_field_value_by_label(tab_content1, "备案状态：")
    raw_cancellation_registration_time = _get_field_value_by_label(tab_content1, "取消备案时间：")
    registration_status, cancellation_registration_time = _normalize_registration_status_fields(
        raw_registration_status,
        raw_cancellation_registration_time,
    )
    parsed_data["registration_status"] = registration_status
    parsed_data["cancellation_registration_time"] = cancellation_registration_time

    # 解析备案专业和主要研究者信息（在 tabContent2 中）
    tab_content2 = tree.css_first("#tabContent2")
    specialty_list: list[dict[str, str]] = []
    if tab_content2:
        table = tab_content2.css_first("table")
        if table:
            tbody = table.css_first("tbody")
            if tbody:
                rows = tbody.css("tr")
                for row in rows:
                    tds = row.css("td")
                    if len(tds) >= 4:
                        specialty_item = {
                            "专业名称": tds[0].text(strip=True),
                            "主要研究者": tds[1].text(strip=True),
                            "职称": tds[2].text(strip=True),
                            "专业备案时间": tds[3].text(strip=True),
                        }
                        specialty_list.append(specialty_item)

    # 将备案专业和主要研究者信息转换为 JSON 字符串
    parsed_data["registered_specialty_and_principal_investigator"] = json.dumps(specialty_list, ensure_ascii=False)

    # 解析监督检查信息（在 tabContent3 中）
    tab_content3 = tree.css_first("#tabContent3")
    inspection_list: list[dict[str, str]] = []
    if tab_content3:
        table = tab_content3.css_first("table")
        if table:
            tbody = table.css_first("tbody")
            if tbody:
                rows = tbody.css("tr")
                for row in rows:
                    tds = row.css("td")
                    if len(tds) >= 4:
                        inspection_item = {
                            "检查日期": tds[0].text(strip=True),
                            "检查类别": tds[1].text(strip=True),
                            "监督检查结果": tds[2].text(strip=True),
                            "处理情况": tds[3].text(strip=True),
                        }
                        inspection_list.append(inspection_item)

    # 将监督检查信息转换为 JSON 字符串
    parsed_data["supervision_inspection_info"] = json.dumps(inspection_list, ensure_ascii=False)

    return parsed_data


def parse_medical_device_from_html(html_content: str) -> dict[str, str]:
    """从 HTML 内容中解析医疗器械临床试验机构备案数据

    Args:
        html_content: HTML 内容字符串

    Returns:
        Dict[str, str]: 解析出的数据字典，键名对应数据库字段名
    """
    tree = HTMLParser(html_content)

    # 解析机构基本信息（在第一个 item 中）
    items = tree.css(".item")
    if not items:
        return {}

    # 第一个 item 是机构基本信息
    first_item = items[0]
    item_content = first_item.css_first(".item-content")
    if not item_content:
        return {}

    parsed_data: dict[str, str] = {}

    # 提取各个字段
    parsed_data["institution_name"] = _get_field_value_by_label(item_content, "机构名称：")
    parsed_data["institution_level"] = _get_field_value_by_label(item_content, "机构级别：")
    parsed_data["address"] = _get_field_value_by_label(item_content, "地址：")

    # 提取其他机构地址（可能有多个，需要合并）
    other_addresses = []
    address_list_groups = item_content.css(".addressList")
    for address_group in address_list_groups:
        textlabel = address_group.css_first(".textlabel")
        if textlabel:
            address_text = textlabel.text(strip=True)
            if address_text:
                other_addresses.append(address_text)

    # 将多个其他机构地址用分号连接
    parsed_data["other_address"] = "；".join(other_addresses) if other_addresses else ""

    parsed_data["contact_person"] = _get_field_value_by_label(item_content, "联系人：")
    parsed_data["contact_info"] = _get_field_value_by_label(item_content, "联系方式：")

    # 医疗器械没有"备案时间（首次）"字段，只有"备案时间"
    parsed_data["first_registration_time"] = ""  # 医疗器械没有此字段
    parsed_data["registration_time"] = _get_field_value_by_label(item_content, "备案时间：")
    raw_registration_status = _get_field_value_by_label(item_content, "备案状态：")
    raw_cancellation_registration_time = _get_field_value_by_label(item_content, "取消备案时间：")
    registration_status, cancellation_registration_time = _normalize_registration_status_fields(
        raw_registration_status,
        raw_cancellation_registration_time,
    )
    parsed_data["registration_status"] = registration_status
    parsed_data["cancellation_registration_time"] = cancellation_registration_time

    # 解析备案专业和主要研究者信息（在第二个 item 中，如果有的话）
    specialty_list: list[dict[str, str]] = []
    if len(items) >= 2:
        second_item = items[1]
        item_content_specialty = second_item.css_first(".item-content")
        if item_content_specialty:
            table = item_content_specialty.css_first("table")
            if table:
                tbody = table.css_first("tbody")
                if tbody:
                    rows = tbody.css("tr")
                    for row in rows:
                        tds = row.css("td")
                        # 医疗器械表格只有3列：专业名称、主要研究者、职称
                        if len(tds) >= 3:
                            specialty_item = {
                                "专业名称": tds[0].text(strip=True),
                                "主要研究者": tds[1].text(strip=True),
                                "职称": tds[2].text(strip=True),
                            }
                            specialty_list.append(specialty_item)

    # 将备案专业和主要研究者信息转换为 JSON 字符串
    parsed_data["registered_specialty_and_principal_investigator"] = json.dumps(specialty_list, ensure_ascii=False)

    # 医疗器械没有监督检查信息，设置为空 JSON 数组
    parsed_data["supervision_inspection_info"] = json.dumps([], ensure_ascii=False)

    return parsed_data


def get_registration_number_from_html(html_content: str) -> str:
    """从 HTML 中解析备案号

    先试药物结构（#tabContent1），再试医疗器械（.item .item-content）。
    未找到或为空则返回空串。

    Args:
        html_content: HTML 内容

    Returns:
        str: 备案号，未找到则 ""
    """
    tree = HTMLParser(html_content)
    # 药物：tabContent1
    tab1 = tree.css_first("#tabContent1")
    if tab1:
        v = _get_field_value_by_label(tab1, "备案号：") or _get_field_value_by_label(tab1, "备案号")
        if v and v.strip():
            return v.strip()
    # 医疗器械：.item .item-content
    for item in tree.css(".item"):
        ic = item.css_first(".item-content")
        if ic:
            v = _get_field_value_by_label(ic, "备案号：") or _get_field_value_by_label(ic, "备案号")
            if v and v.strip():
                return v.strip()
    return ""


def parse_from_html(html_content: str, registration_number: str) -> dict[str, str]:
    """从 HTML 内容中解析结构化数据（根据备案号前缀自动选择解析函数）

    Args:
        html_content: HTML 内容字符串
        registration_number: 备案号（用于判断类型和错误处理）

    Returns:
        Dict[str, str]: 解析出的数据字典，键名对应数据库字段名

    Raises:
        ValueError: 当备案号前缀无法匹配时抛出
    """
    if registration_number.startswith("药临床机构备字"):
        return parse_drug_from_html(html_content)
    elif registration_number.startswith("械临机构备"):
        return parse_medical_device_from_html(html_content)
    else:
        raise ValueError(f"无法识别备案号类型: {registration_number}。支持的备案号前缀: '药临床机构备字' 或 '械临机构备'")
