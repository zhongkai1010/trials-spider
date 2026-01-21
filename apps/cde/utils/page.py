"""CDE 页面/HTML 解析工具模块（自 cde_parser.utils.html 迁移）

提供从 HTML 字符串解析提取临床试验数据的功能，
包括登记号、药物名称、试验信息、研究者信息等各种字段。
"""

import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import orjson
from selectolax.parser import HTMLParser


def _get_domestic_and_foreign(value: str) -> Tuple[str, str]:
    """
    解析国内和国际信息

    Args:
        value: 包含"国内"和"国际"的字符串

    Returns:
        tuple: (国内值, 国际值)
    """
    domestic_value = ""
    foreign_value = ""

    # 检查是否同时包含"国内"和"国际"
    has_domestic = "国内" in value
    has_foreign = "国际" in value

    if has_domestic and has_foreign:
        # 分割字符串
        parts = value.split("；")
        if len(parts) >= 2:
            domestic_value = (
                parts[0]
                .replace("登记人暂未填写该信息", "")
                .replace("国内", "")
                .replace(":", "")
                .replace("：", "")
                .replace("；", "")
                .strip()
            )
            foreign_value = (
                parts[1]
                .replace("登记人暂未填写该信息", "")
                .replace("国际", "")
                .replace(":", "")
                .replace("：", "")
                .replace("；", "")
                .strip()
            )
    elif has_domestic:
        domestic_value = (
            value.replace("登记人暂未填写该信息", "")
            .replace("国内", "")
            .replace(":", "")
            .replace("：", "")
            .replace("；", "")
            .strip()
        )
    elif has_foreign:
        foreign_value = (
            value.replace("登记人暂未填写该信息", "")
            .replace("国际", "")
            .replace(":", "")
            .replace("：", "")
            .replace("；", "")
            .strip()
        )

    return domestic_value, foreign_value


def _get_try_integer(value: str) -> Optional[int]:
    """
    尝试将字符串转换为整数

    Args:
        value: 字符串值

    Returns:
        Optional[int]: 转换后的整数，如果失败返回 None
    """
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def _get_try_datetime(value: str) -> Optional[datetime]:
    """
    尝试将字符串转换为日期时间

    Args:
        value: 字符串值

    Returns:
        Optional[datetime]: 转换后的日期时间，如果失败返回 None
    """
    if not value:
        return None
    try:
        # 尝试 ISO 格式
        return datetime.fromisoformat(value)
    except (ValueError, TypeError):
        try:
            # 尝试常见日期格式
            formats = ["%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S"]
            for fmt in formats:
                try:
                    return datetime.strptime(value, fmt)
                except ValueError:
                    continue
        except Exception:
            pass
    return None


def parse_from_html(html: str) -> Dict:
    """
    从 HTML 字符串解析数据

    Args:
        html: HTML 字符串

    Returns:
        Dict: 解析后的数据字典
    """
    tree = HTMLParser(html)
    return create_project(tree)


def get_date_of_first_public_disclosure(tree: HTMLParser) -> str:
    """
    首次公示信息日期

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 首次公示信息日期
    """
    element = tree.css_first(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(1) > div:nth-of-type(2) > "
        "div > table > tbody > tr:nth-of-type(2) > td:nth-of-type(2)"
    )
    return element.text(strip=True) if element else ""


def get_registration_number(tree: HTMLParser) -> str:
    """
    登记号

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 登记号
    """
    element = tree.css_first(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(1) > div:nth-of-type(2) > "
        "div > table > tbody > tr:nth-of-type(1) > td:nth-of-type(1)"
    )
    return element.text(strip=True) if element else ""


def get_related_registration_number(tree: HTMLParser) -> str:
    """
    相关登记号

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 相关登记号
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(1) > tbody > tr:nth-of-type(2) > td"
    )
    return elements[0].text(strip=True) if elements else ""


def get_drug_name(tree: HTMLParser) -> str:
    """
    药物名称

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 药物名称
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(1) > tbody > tr:nth-of-type(3) > td"
    )
    if elements:
        value = elements[0].text(strip=True)
        # 分割"曾用名"
        parts = value.split("曾用名")
        return parts[0].strip() if parts else ""
    return ""


def get_former_name(tree: HTMLParser) -> str:
    """
    曾用名

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 曾用名
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(1) > tbody > tr:nth-of-type(3) > td"
    )
    if elements:
        value = elements[0].text(strip=True)
        parts = value.split("曾用名")
        if len(parts) > 1:
            return parts[1].replace(":", "").replace("：", "").strip()
    return ""


def get_drug_type(tree: HTMLParser) -> str:
    """
    药物类型

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 药物类型
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(1) > tbody > tr:nth-of-type(4) > td"
    )
    return elements[0].text(strip=True) if elements else ""


def get_clinical_trial_application_acceptance_number(tree: HTMLParser) -> str:
    """
    临床申请受理号

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 临床申请受理号
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(1) > tbody > tr:nth-of-type(5) > td"
    )
    return elements[0].text(strip=True) if elements else ""


def get_indications(tree: HTMLParser) -> str:
    """
    适应症

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 适应症
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(1) > tbody > tr:nth-of-type(6) > td"
    )
    return elements[0].text(strip=True) if elements else ""


def get_trial_professional_title(tree: HTMLParser) -> str:
    """
    试验专业题目

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 试验专业题目
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(1) > tbody > tr:nth-of-type(7) > td"
    )
    return elements[0].text(strip=True) if elements else ""


def get_trial_popular_title(tree: HTMLParser) -> str:
    """
    试验通俗题目

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 试验通俗题目
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(1) > tbody > tr:nth-of-type(8) > td"
    )
    return elements[0].text(strip=True) if elements else ""


def get_trial_protocol_number(tree: HTMLParser) -> str:
    """
    试验方案编号

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 试验方案编号
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(1) > tbody > tr:nth-of-type(9) > td:nth-of-type(1)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_latest_protocol_version_number(tree: HTMLParser) -> str:
    """
    方案最新版本号

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 方案最新版本号
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(1) > tbody > tr:nth-of-type(9) > td:nth-of-type(2)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_version_date(tree: HTMLParser) -> str:
    """
    版本日期

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 版本日期
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(1) > tbody > tr:nth-of-type(10) > td:nth-of-type(1)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_is_the_protocol_for_combination_therapy(tree: HTMLParser) -> str:
    """
    方案是否为联合用药

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 方案是否为联合用药
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(1) > tbody > tr:nth-of-type(10) > td:nth-of-type(2)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_applicant_contact(tree: HTMLParser) -> List[str]:
    """
    申请联系人

    Args:
        tree: HTMLParser 对象

    Returns:
        List[str]: 申请联系人列表
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(2) > tbody > tr:nth-of-type(1) > td > div"
    )
    items = []
    for element in elements:
        input_elem = element.css_first("div > input")
        value = input_elem.attributes.get("value") if input_elem else None
        if value:
            items.append(value)
    return items


def get_contact_person_name(tree: HTMLParser) -> str:
    """
    联系人姓名

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 联系人姓名
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(2) > tbody > tr:nth-of-type(2) > td:nth-of-type(1)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_contact_person_telephone(tree: HTMLParser) -> str:
    """
    联系人座机

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 联系人座机
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(2) > tbody > tr:nth-of-type(2) > td:nth-of-type(2)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_contact_person_mobile_phone(tree: HTMLParser) -> str:
    """
    联系人手机号

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 联系人手机号
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(2) > tbody > tr:nth-of-type(2) > td:nth-of-type(3)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_contact_person_email(tree: HTMLParser) -> str:
    """
    联系人Email

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 联系人Email
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(2) > tbody > tr:nth-of-type(3) > td:nth-of-type(1)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_contact_person_postal_address(tree: HTMLParser) -> str:
    """
    联系人邮政地址

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 联系人邮政地址
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(2) > tbody > tr:nth-of-type(3) > td:nth-of-type(2)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_contact_person_postal_code(tree: HTMLParser) -> str:
    """
    联系人邮编

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 联系人邮编
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(2) > tbody > tr:nth-of-type(3) > td:nth-of-type(3)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_trial_purpose(tree: HTMLParser) -> str:
    """
    试验目的

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 试验目的
    """
    html = tree.html or ""
    pattern = re.compile(
        r'<div class="sDPTit2">\s*1、试验目的\s*</div>(.*?)<div', re.DOTALL
    )
    match = pattern.search(html) if html else None
    if match:
        return match.group(1).strip()
    return ""


def get_trial_classification(tree: HTMLParser) -> str:
    """
    试验分类

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 试验分类
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(3) > tbody > tr:nth-of-type(1) > td:nth-of-type(1)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_trial_phase(tree: HTMLParser) -> str:
    """
    试验分期

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 试验分期
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(3) > tbody > tr:nth-of-type(1) > td:nth-of-type(2)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_design_type(tree: HTMLParser) -> str:
    """
    设计类型

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 设计类型
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(3) > tbody > tr:nth-of-type(1) > td:nth-of-type(3)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_randomization(tree: HTMLParser) -> str:
    """
    随机化

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 随机化
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(3) > tbody > tr:nth-of-type(2) > td:nth-of-type(1)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_blinding(tree: HTMLParser) -> str:
    """
    盲法

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 盲法
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(3) > tbody > tr:nth-of-type(2) > td:nth-of-type(2)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_trial_scope(tree: HTMLParser) -> str:
    """
    试验范围

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 试验范围
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(3) > tbody > tr:nth-of-type(2) > td:nth-of-type(3)"
    )
    return elements[0].text(strip=True) if elements else ""


def get_age(tree: HTMLParser) -> str:
    """
    年龄

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 年龄
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(4) > tbody > tr:nth-of-type(1) > td"
    )
    return elements[0].text(strip=True) if elements else ""


def get_gender(tree: HTMLParser) -> str:
    """
    性别

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 性别
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(4) > tbody > tr:nth-of-type(2) > td"
    )
    return elements[0].text(strip=True) if elements else ""


def get_healthy_volunteers(tree: HTMLParser) -> str:
    """
    健康受试者

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 健康受试者
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(4) > tbody > tr:nth-of-type(3) > td"
    )
    return elements[0].text(strip=True) if elements else ""


def get_inclusion_criteria(tree: HTMLParser) -> List[str]:
    """
    入选标准

    Args:
        tree: HTMLParser 对象

    Returns:
        List[str]: 入选标准列表
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(4) > tbody > tr:nth-of-type(4) > td > table > tbody > tr"
    )
    items = []
    for element in elements:
        td = element.css_first("td:nth-of-type(2)")
        if td:
            text = td.text(strip=True)
            if text:
                items.append(text)
    return items


def get_exclusion_criteria(tree: HTMLParser) -> List[str]:
    """
    排除标准

    Args:
        tree: HTMLParser 对象

    Returns:
        List[str]: 排除标准列表
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(4) > tbody > tr:nth-of-type(5) > td > table > tbody > tr"
    )
    items = []
    for element in elements:
        td = element.css_first("td:nth-of-type(2)")
        if td:
            text = td.text(strip=True)
            if text:
                items.append(text)
    return items


def get_trial_medication(tree: HTMLParser) -> List[Dict[str, str]]:
    """
    试验药

    Args:
        tree: HTMLParser 对象

    Returns:
        List[Dict[str, str]]: 试验药列表，每个字典包含 number, name, usage
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(5) > tbody > tr:nth-of-type(1) > td > table > tbody > tr"
    )
    medicines = []
    for element in elements:
        number_elem = element.css_first("td:nth-of-type(1)")
        if number_elem and number_elem.text(strip=True):
            medicine = {
                "number": number_elem.text(strip=True),
                "name": "",
                "usage": "",
            }
            name_elem = element.css_first("td:nth-of-type(2)")
            if name_elem:
                medicine["name"] = name_elem.text(strip=True)
            usage_elem = element.css_first("td:nth-of-type(3)")
            if usage_elem:
                medicine["usage"] = usage_elem.text(strip=True)
            medicines.append(medicine)
    return medicines


def get_control_medication(tree: HTMLParser) -> List[Dict[str, str]]:
    """
    对照药

    Args:
        tree: HTMLParser 对象

    Returns:
        List[Dict[str, str]]: 对照药列表，每个字典包含 number, name, usage
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(5) > tbody > tr:nth-of-type(2) > td > table > tbody > tr"
    )
    medicines = []
    for element in elements:
        number_elem = element.css_first("td:nth-of-type(1)")
        if number_elem and number_elem.text(strip=True):
            medicine = {
                "number": number_elem.text(strip=True),
                "name": "",
                "usage": "",
            }
            name_elem = element.css_first("td:nth-of-type(2)")
            if name_elem:
                medicine["name"] = name_elem.text(strip=True)
            usage_elem = element.css_first("td:nth-of-type(3)")
            if usage_elem:
                medicine["usage"] = usage_elem.text(strip=True)
            medicines.append(medicine)
    return medicines


def get_primary_endpoint_and_timing_of_assessment(
    tree: HTMLParser,
) -> List[Dict[str, str]]:
    """
    主要终点指标及评价时间

    Args:
        tree: HTMLParser 对象

    Returns:
        List[Dict[str, str]]: 主要终点指标列表
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(6) > tbody > tr:nth-of-type(1) > td > table > tbody > tr"
    )
    endpoint_metrics = []
    for element in elements:
        number_elem = element.css_first("td:nth-of-type(1)")
        if number_elem and number_elem.text(strip=True):
            metric = {
                "number": number_elem.text(strip=True),
                "indicator": "",
                "evaluation_time": "",
                "primary_endpoint": "",
            }
            indicator_elem = element.css_first("td:nth-of-type(2)")
            if indicator_elem:
                metric["indicator"] = indicator_elem.text(strip=True)
            eval_time_elem = element.css_first("td:nth-of-type(3)")
            if eval_time_elem:
                metric["evaluation_time"] = eval_time_elem.text(strip=True)
                metric["primary_endpoint"] = eval_time_elem.text(strip=True)
            endpoint_metrics.append(metric)
    return endpoint_metrics


def get_secondary_endpoint_and_timing_of_assessment(
    tree: HTMLParser,
) -> List[Dict[str, str]]:
    """
    次要终点指标及评价时间

    Args:
        tree: HTMLParser 对象

    Returns:
        List[Dict[str, str]]: 次要终点指标列表
    """
    elements = tree.css(
        "html > body > main > div:nth-of-type(2) > div > div > div > div > "
        "div:nth-of-type(5) > div > div:nth-of-type(2) > div:nth-of-type(2) > "
        "div > table:nth-of-type(6) > tbody > tr:nth-of-type(2) > td > table > tbody > tr"
    )
    endpoint_metrics = []
    for element in elements:
        number_elem = element.css_first("td:nth-of-type(1)")
        if number_elem and number_elem.text(strip=True):
            metric = {
                "number": number_elem.text(strip=True),
                "indicator": "",
                "evaluation_time": "",
                "primary_endpoint": "",
            }
            indicator_elem = element.css_first("td:nth-of-type(2)")
            if indicator_elem:
                metric["indicator"] = indicator_elem.text(strip=True)
            eval_time_elem = element.css_first("td:nth-of-type(3)")
            if eval_time_elem:
                metric["evaluation_time"] = eval_time_elem.text(strip=True)
                metric["primary_endpoint"] = eval_time_elem.text(strip=True)
            endpoint_metrics.append(metric)
    return endpoint_metrics


def get_data_monitoring_committee(tree: HTMLParser) -> str:
    """
    数据安全监查委员会

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 数据安全监查委员会信息
    """
    html = tree.html or ""
    pattern = re.compile(
        r'<div class="sDPTit2">\s*6、数据安全监查委员会（DMC）\s*</div>(.*?)<div',
        re.DOTALL,
    )
    match = pattern.search(html) if html else None
    if match:
        return match.group(1).strip()
    return ""


def get_insurance_purchased(tree: HTMLParser) -> str:
    """
    是否购买保险

    Args:
        tree: HTMLParser 对象

    Returns:
        str: 是否购买保险
    """
    html = tree.html or ""
    pattern = re.compile(
        r'<div class="sDPTit2">\s*7、是否购买保险\s*</div>(.*?)<div', re.DOTALL
    )
    match = pattern.search(html) if html else None
    if match:
        return match.group(1).strip()
    return ""


def get_principal_investigator_information(
    tree: HTMLParser,
) -> List[Dict[str, str]]:
    """
    主要研究者信息

    Args:
        tree: HTMLParser 对象

    Returns:
        List[Dict[str, str]]: 主要研究者信息列表
    """
    html = tree.html or ""
    pattern = re.compile(
        r'<div class="sDPTit2">\s*1、主要研究者信息\s*</div>(.*?)<div class="sDPTit2">',
        re.DOTALL,
    )
    match = pattern.search(html) if html else None
    if match:
        section_html = match.group(1).strip()
        section_tree = HTMLParser(section_html)
        tables = section_tree.css("table")
        investigators = []
        for table in tables:
            investigator = {
                "number": "",
                "name": "",
                "title": "",
                "degree": "",
                "phone": "",
                "email": "",
                "postal_address": "",
                "postal_code": "",
                "organization_name": "",
            }
            number_elem = table.css_first(
                "tbody > tr:nth-of-type(1) > th:nth-of-type(1)"
            )
            if number_elem:
                investigator["number"] = number_elem.text(strip=True)
            name_elem = table.css_first("tbody > tr:nth-of-type(1) > td:nth-of-type(1)")
            if name_elem:
                investigator["name"] = name_elem.text(strip=True)
            degree_elem = table.css_first(
                "tbody > tr:nth-of-type(1) > td:nth-of-type(2)"
            )
            if degree_elem:
                investigator["degree"] = degree_elem.text(strip=True)
            title_elem = table.css_first(
                "tbody > tr:nth-of-type(1) > td:nth-of-type(3)"
            )
            if title_elem:
                investigator["title"] = title_elem.text(strip=True)
            phone_elem = table.css_first(
                "tbody > tr:nth-of-type(2) > td:nth-of-type(1)"
            )
            if phone_elem:
                investigator["phone"] = phone_elem.text(strip=True)
            email_elem = table.css_first(
                "tbody > tr:nth-of-type(2) > td:nth-of-type(2)"
            )
            if email_elem:
                investigator["email"] = email_elem.text(strip=True)
            address_elem = table.css_first(
                "tbody > tr:nth-of-type(2) > td:nth-of-type(3)"
            )
            if address_elem:
                investigator["postal_address"] = address_elem.text(strip=True)
            postal_elem = table.css_first(
                "tbody > tr:nth-of-type(3) > td:nth-of-type(1)"
            )
            if postal_elem:
                investigator["postal_code"] = postal_elem.text(strip=True)
            org_elem = table.css_first("tbody > tr:nth-of-type(3) > td:nth-of-type(2)")
            if org_elem:
                investigator["organization_name"] = org_elem.text(strip=True)
            investigators.append(investigator)
        return investigators
    return []


def get_information_on_participating_institutions(
    tree: HTMLParser,
) -> List[Dict[str, str]]:
    """
    各参加机构信息

    Args:
        tree: HTMLParser 对象

    Returns:
        List[Dict[str, str]]: 各参加机构信息列表
    """
    html = tree.html or ""
    pattern = re.compile(
        r'<div class="sDPTit2">\s*2、各参加机构信息\s*</div>(.*?)<div class="searchDetailPartTit">',
        re.DOTALL,
    )
    match = pattern.search(html) if html else None
    if match:
        section_html = match.group(1).strip()
        section_tree = HTMLParser(section_html)
        rows = section_tree.css("tr")
        items = []
        for row in rows:
            first_td = row.css_first("td:nth-of-type(1)")
            if first_td and first_td.text(strip=True):
                item = {
                    "number": "",
                    "organization_name": "",
                    "principal": "",
                    "region": "",
                    "province": "",
                    "city": "",
                }
                number_elem = row.css_first("td:nth-of-type(1)")
                if number_elem:
                    item["number"] = number_elem.text(strip=True)
                org_elem = row.css_first("td:nth-of-type(2)")
                if org_elem:
                    item["organization_name"] = org_elem.text(strip=True)
                principal_elem = row.css_first("td:nth-of-type(3)")
                if principal_elem:
                    item["principal"] = principal_elem.text(strip=True)
                region_elem = row.css_first("td:nth-of-type(4)")
                if region_elem:
                    item["region"] = region_elem.text(strip=True)
                province_elem = row.css_first("td:nth-of-type(5)")
                if province_elem:
                    item["province"] = province_elem.text(strip=True)
                city_elem = row.css_first("td:nth-of-type(6)")
                if city_elem:
                    item["city"] = city_elem.text(strip=True)
                items.append(item)
        return items
    return []


def get_ethics_committee_information(tree: HTMLParser) -> List[Dict[str, str]]:
    """
    伦理委员会信息

    Args:
        tree: HTMLParser 对象

    Returns:
        List[Dict[str, str]]: 伦理委员会信息列表
    """
    html = tree.html or ""
    pattern = re.compile(
        r'<div class="searchDetailPartTit">\s*五、伦理委员会信息\s*</div>(.*?)<div class="searchDetailPartTit">',
        re.DOTALL,
    )
    match = pattern.search(html) if html else None
    if match:
        section_html = match.group(1).strip()
        section_tree = HTMLParser(section_html)
        rows = section_tree.css("tr")
        items = []
        for row in rows:
            first_td = row.css_first("td:nth-of-type(1)")
            if first_td and first_td.text(strip=True):
                ethics_committee = {
                    "number": "",
                    "name": "",
                    "review_conclusion": "",
                    "approval_date": "",
                }
                number_elem = row.css_first("td:nth-of-type(1)")
                if number_elem:
                    ethics_committee["number"] = number_elem.text(strip=True)
                name_elem = row.css_first("td:nth-of-type(2)")
                if name_elem:
                    ethics_committee["name"] = name_elem.text(strip=True)
                conclusion_elem = row.css_first("td:nth-of-type(3)")
                if conclusion_elem:
                    ethics_committee["review_conclusion"] = conclusion_elem.text(
                        strip=True
                    )
                date_elem = row.css_first("td:nth-of-type(4)")
                if date_elem:
                    ethics_committee["approval_date"] = date_elem.text(strip=True)
                items.append(ethics_committee)
        return items
    return []


def get_trial_status(tree: HTMLParser) -> Dict[str, str]:
    """
    试验状态

    从正则匹配的文本中：按空格拆分，取第一段为 trial_status；
    提取中文括号（）内的文本为 trial_status_desc，例如「进行中（招募完成）」→
    trial_status=\"进行中\"，trial_status_desc=\"招募完成\"。

    Args:
        tree: HTMLParser 对象

    Returns:
        Dict[str, str]: {"trial_status": "...", "trial_status_desc": "..."}
    """
    result = {"trial_status": "", "trial_status_desc": ""}
    html = tree.html or ""
    pattern = re.compile(
        r'<div class="sDPTit2">\s*1、试验状态\s*</div>(.*?)<div', re.DOTALL
    )
    match = pattern.search(html) if html else None
    if not match:
        return result

    raw = match.group(1).strip()
    # 优先从表格单元取文本，否则去掉 HTML 标签
    section_tree = HTMLParser(raw)
    td = section_tree.css_first("td")
    text = td.text(strip=True) if td else re.sub(r"<[^>]+>", "", raw).strip()

    if not text:
        return result

    # trial_status：按空格拆分，取第一个
    parts = text.split()
    result["trial_status"] = (parts[0] if parts else "").strip()

    # trial_status_desc：提取中文括号 （） 内的文本
    desc_m = re.search(r"（([^）]*)）", text)
    if desc_m:
        result["trial_status_desc"] = desc_m.group(1).strip()

    return result


def get_number_of_participants(tree: HTMLParser) -> Dict[str, str]:
    """
    试验人数

    Args:
        tree: HTMLParser 对象

    Returns:
        Dict[str, str]: 试验人数信息
    """
    html = tree.html or ""
    pattern = re.compile(
        r'<div class="sDPTit2">\s*2、试验人数\s*</div>(.*?)<div', re.DOTALL
    )
    match = pattern.search(html) if html else None
    if match:
        section_html = match.group(1).strip()
        section_tree = HTMLParser(section_html)

        participants_number = {
            "target_enrollment":"",
            "current_enrollment":"",
            "total_actual_enrollment":"",
            "target_enrollment_domestic": "",
            "target_enrollment_foreign": "",
            "current_enrollment_domestic": "",
            "current_enrollment_foreign": "",
            "total_actual_enrollment_domestic": "",
            "total_actual_enrollment_foreign": "",
        }

        # 目标入组人数
        target_elem = section_tree.css_first("tr:nth-of-type(1) > td")
        if target_elem:
            target_value = target_elem.text(strip=True)
            participants_number["target_enrollment"] = target_value
            domestic, foreign = _get_domestic_and_foreign(target_value)
            participants_number["target_enrollment_domestic"] = domestic
            participants_number["target_enrollment_foreign"] = foreign

        # 已入组人数
        current_elem = section_tree.css_first("tr:nth-of-type(2) > td")
        if current_elem:
            current_value = current_elem.text(strip=True)
            participants_number["current_enrollment"] = current_value
            domestic, foreign = _get_domestic_and_foreign(current_value)
            participants_number["current_enrollment_domestic"] = domestic
            participants_number["current_enrollment_foreign"] = foreign

        # 实际入组总人数
        total_elem = section_tree.css_first("tr:nth-of-type(3) > td")
        if total_elem:
            total_value = total_elem.text(strip=True)
            participants_number["total_actual_enrollment"] = total_value
            domestic, foreign = _get_domestic_and_foreign(total_value)
            participants_number["total_actual_enrollment_domestic"] = domestic
            participants_number["total_actual_enrollment_foreign"] = foreign

        return participants_number
    return {
        "target_enrollment":"",
        "current_enrollment":"",
        "total_actual_enrollment":"",
        "target_enrollment_domestic": "",
        "target_enrollment_foreign": "",
        "current_enrollment_domestic": "",
        "current_enrollment_foreign": "",
        "total_actual_enrollment_domestic": "",
        "total_actual_enrollment_foreign": "",
    }


def get_subject_recruitment_and_trial_completion_date(
    tree: HTMLParser,
) -> Dict[str, str]:
    """
    受试者招募及试验完成日期

    Args:
        tree: HTMLParser 对象

    Returns:
        Dict[str, str]: 日期信息
    """
    html = tree.html or ""
    pattern = re.compile(
        r'<div class="sDPTit2">\s*3、受试者招募及试验完成日期\s*</div>(.*?)<div',
        re.DOTALL,
    )
    match = pattern.search(html) if html else None
    if match:
        section_html = match.group(1).strip()
        section_tree = HTMLParser(section_html)

        trial_date = {
            "first_consent_date_domestic": "",
            "first_consent_date_foreign": "",
            "first_enrollment_date_domestic": "",
            "first_enrollment_date_foreign": "",
            "completion_date_domestic": "",
            "completion_date_foreign": "",
        }

        # 第一例受试者签署知情同意书日期
        first_consent_elem = section_tree.css_first("tr:nth-of-type(1) > td")
        if first_consent_elem:
            consent_value = first_consent_elem.text(strip=True)
            domestic, foreign = _get_domestic_and_foreign(consent_value)
            trial_date["first_consent_date_domestic"] = domestic
            trial_date["first_consent_date_foreign"] = foreign

        # 第一例受试者入组日期
        first_enrollment_elem = section_tree.css_first("tr:nth-of-type(2) > td")
        if first_enrollment_elem:
            enrollment_value = first_enrollment_elem.text(strip=True)
            domestic, foreign = _get_domestic_and_foreign(enrollment_value)
            trial_date["first_enrollment_date_domestic"] = domestic
            trial_date["first_enrollment_date_foreign"] = foreign

        # 完成日期
        completion_elem = section_tree.css_first("tr:nth-of-type(3) > td")
        if completion_elem:
            completion_value = completion_elem.text(strip=True)
            domestic, foreign = _get_domestic_and_foreign(completion_value)
            trial_date["completion_date_domestic"] = domestic
            trial_date["completion_date_foreign"] = foreign

        return trial_date
    return {
        "first_consent_date_domestic": "",
        "first_consent_date_foreign": "",
        "first_enrollment_date_domestic": "",
        "first_enrollment_date_foreign": "",
        "completion_date_domestic": "",
        "completion_date_foreign": "",
    }


def get_trial_results_summary(tree: HTMLParser) -> List[Dict[str, str]]:
    """
    临床试验结果摘要

    Args:
        tree: HTMLParser 对象

    Returns:
        List[Dict[str, str]]: 临床试验结果摘要列表
    """
    html = tree.html or ""
    pattern = re.compile(
        r'<div class="searchDetailPartTit">\s*七、临床试验结果摘要\s*</div>(.*?)<div class="searchDetailPartTit">',
        re.DOTALL,
    )
    match = pattern.search(html) if html else None
    if match:
        section_html = match.group(1).strip()
        section_tree = HTMLParser(section_html)
        rows = section_tree.css("tr")
        items = []
        for row in rows:
            first_td = row.css_first("td:nth-of-type(1)")
            if first_td and first_td.text(strip=True):
                summary = {
                    "number": "",
                    "version_number": "",
                    "version_date": "",
                }
                number_elem = row.css_first("td:nth-of-type(1)")
                if number_elem:
                    summary["number"] = number_elem.text(strip=True)
                version_elem = row.css_first("td:nth-of-type(2)")
                if version_elem:
                    summary["version_number"] = version_elem.text(strip=True)
                date_elem = row.css_first("td:nth-of-type(3)")
                if date_elem:
                    summary["version_date"] = date_elem.text(strip=True)
                items.append(summary)
        return items
    return []


def create_project(tree: HTMLParser) -> Dict:
    """
    解析文件，创建 CDE 项目数据字典

    Args:
        tree: HTMLParser 对象

    Returns:
        Dict: CDE 项目数据字典
    """
    project = {}

    # 基本信息
    # 首次公示信息日期
    first_public_date = get_date_of_first_public_disclosure(tree)
    first_public_date_dt = _get_try_datetime(first_public_date)
    project["first_public_info_date"] = (
        first_public_date_dt.isoformat() if first_public_date_dt else ""
    )

    # （一）题目和背景信息
    # 1. 登记号
    project["registration_number"] = get_registration_number(tree)

    # 2. 相关登记号
    project["related_registration_number"] = get_related_registration_number(tree)

    # 3. 药物名称
    project["drug_name"] = get_drug_name(tree)

    # 4. 曾用名
    project["former_name"] = get_former_name(tree)

    # 5. 药物类型
    project["drug_type"] = get_drug_type(tree)

    # 6. 受理号/备案号
    project["acceptance_number"] = get_clinical_trial_application_acceptance_number(
        tree
    )

    # 8. 适应症
    project["indication"] = get_indications(tree)

    # 9. 试验专业题目
    project["professional_title"] = get_trial_professional_title(tree)

    # 10. 试验通俗题目
    project["popular_title"] = get_trial_popular_title(tree)

    # 11. 试验方案编号
    project["trial_protocol_number"] = get_trial_protocol_number(tree)

    # 13. 方案最新版本号
    project["latest_protocol_version"] = get_latest_protocol_version_number(tree)

    # 14. 版本日期
    version_date = get_version_date(tree)
    version_date_dt = _get_try_datetime(version_date)
    project["version_date"] = version_date_dt.isoformat() if version_date_dt else ""

    # 15. 是否联合用药
    project["combined_medication"] = get_is_the_protocol_for_combination_therapy(tree)

    # （二）申请人信息
    # 1. 申请人名称
    project["applicant_name"] = orjson.dumps(get_applicant_contact(tree)).decode(
        "utf-8"
    )

    # 2. 联系人姓名
    project["contact_name"] = get_contact_person_name(tree)

    # 3. 联系人座机
    project["contact_landline"] = get_contact_person_telephone(tree)

    # 4. 联系人手机号
    project["contact_mobile"] = get_contact_person_mobile_phone(tree)

    # 5. 联系人 Email
    project["contact_email"] = get_contact_person_email(tree)

    # 6. 联系人邮政地址
    project["contact_address"] = get_contact_person_postal_address(tree)

    # 7. 联系人邮编
    project["contact_zip_code"] = get_contact_person_postal_code(tree)

    # （三）临床试验信息
    # 1. 试验目的
    project["trial_purpose"] = get_trial_purpose(tree)

    # 2.1 试验分类
    project["trial_classification"] = get_trial_classification(tree)

    # 2.2 试验分期
    project["trial_phase"] = get_trial_phase(tree)

    # 2.3 设计类型
    project["design_type"] = get_design_type(tree)

    # 2.4 随机化
    project["randomization"] = get_randomization(tree)

    # 2.5 盲法
    project["blinding"] = get_blinding(tree)

    # 2.6 试验范围
    project["trial_scope"] = get_trial_scope(tree)

    # 3. 受试者信息
    # 3.1 年龄
    project["age"] = get_age(tree)

    # 3.2 性别
    project["gender"] = get_gender(tree)

    # 3.3 健康受试者
    project["healthy_volunteers"] = get_healthy_volunteers(tree)

    # 3.4 入选标准
    project["inclusion_criteria"] = orjson.dumps(get_inclusion_criteria(tree)).decode(
        "utf-8"
    )

    # 3.5 排除标准
    project["exclusion_criteria"] = orjson.dumps(get_exclusion_criteria(tree)).decode(
        "utf-8"
    )

    # 4. 试验分组
    # 4.1 试验药
    project["test_drug"] = orjson.dumps(get_trial_medication(tree)).decode("utf-8")

    # 4.2 对照药
    project["control_drug"] = orjson.dumps(get_control_medication(tree)).decode("utf-8")

    # 5. 终点指标
    # 5.1 主要终点指标及评价时间
    project["primary_endpoints"] = orjson.dumps(
        get_primary_endpoint_and_timing_of_assessment(tree)
    ).decode("utf-8")

    # 5.2 次要终点指标及评价时间
    project["secondary_endpoints"] = orjson.dumps(
        get_secondary_endpoint_and_timing_of_assessment(tree)
    ).decode("utf-8")

    # 6. 数据安全监查委员会（DMC）
    project["data_monitoring_committee"] = get_data_monitoring_committee(tree)

    # 7. 为受试者购买试验伤害保险
    project["insurance_for_subjects"] = get_insurance_purchased(tree)

    # （四）研究者信息
    # 1. 主要研究者信息
    project["principal_investigator_info"] = orjson.dumps(
        get_principal_investigator_information(tree)
    ).decode("utf-8")

    # 2. 各参加机构信息
    project["participating_institutions_info"] = orjson.dumps(
        get_information_on_participating_institutions(tree)
    ).decode("utf-8")

    # （五）伦理委员会信息
    project["ethics_committee_info"] = orjson.dumps(
        get_ethics_committee_information(tree)
    ).decode("utf-8")

    # （六）试验状态信息
    # 1. 试验状态、试验状态描述
    trial_status_data = get_trial_status(tree)
    project["trial_status"] = trial_status_data["trial_status"]
    project["trial_status_desc"] = trial_status_data["trial_status_desc"]

    # 2. 试验人数
    participants_number = get_number_of_participants(tree)

    project["target_enrollment"] = participants_number["target_enrollment"]
    project["current_enrollment"] = participants_number["current_enrollment"]
    project["total_actual_enrollment"] = participants_number["total_actual_enrollment"]

    project["target_enrollment_domestic"] = _get_try_integer(
        participants_number["target_enrollment_domestic"]
    )
    project["target_enrollment_foreign"] = _get_try_integer(
        participants_number["target_enrollment_foreign"]
    )
    project["current_enrollment_domestic"] = _get_try_integer(
        participants_number["current_enrollment_domestic"]
    )
    project["current_enrollment_foreign"] = _get_try_integer(
        participants_number["current_enrollment_foreign"]
    )
    project["total_actual_enrollment_domestic"] = _get_try_integer(
        participants_number["total_actual_enrollment_domestic"]
    )
    project["total_actual_enrollment_foreign"] = _get_try_integer(
        participants_number["total_actual_enrollment_foreign"]
    )

    # 3. 受试者招募及试验完成日期
    trial_completion_date = get_subject_recruitment_and_trial_completion_date(tree)
    first_consent_date_domestic_dt = _get_try_datetime(
        trial_completion_date["first_consent_date_domestic"]
    )
    project["first_consent_date_domestic"] = (
        first_consent_date_domestic_dt.isoformat()
        if first_consent_date_domestic_dt
        else ""
    )
    first_consent_date_foreign_dt = _get_try_datetime(
        trial_completion_date["first_consent_date_foreign"]
    )
    project["first_consent_date_foreign"] = (
        first_consent_date_foreign_dt.isoformat()
        if first_consent_date_foreign_dt
        else ""
    )
    first_enrollment_date_domestic_dt = _get_try_datetime(
        trial_completion_date["first_enrollment_date_domestic"]
    )
    project["first_enrollment_date_domestic"] = (
        first_enrollment_date_domestic_dt.isoformat()
        if first_enrollment_date_domestic_dt
        else ""
    )
    first_enrollment_date_foreign_dt = _get_try_datetime(
        trial_completion_date["first_enrollment_date_foreign"]
    )
    project["first_enrollment_date_foreign"] = (
        first_enrollment_date_foreign_dt.isoformat()
        if first_enrollment_date_foreign_dt
        else ""
    )
    completion_date_domestic_dt = _get_try_datetime(
        trial_completion_date["completion_date_domestic"]
    )
    project["completion_date_domestic"] = (
        completion_date_domestic_dt.isoformat() if completion_date_domestic_dt else ""
    )
    completion_date_foreign_dt = _get_try_datetime(
        trial_completion_date["completion_date_foreign"]
    )
    project["completion_date_foreign"] = (
        completion_date_foreign_dt.isoformat() if completion_date_foreign_dt else ""
    )

    # （八）临床试验结果摘要
    project["clinical_trial_results_summary"] = orjson.dumps(
        get_trial_results_summary(tree)
    ).decode("utf-8")

    return project
