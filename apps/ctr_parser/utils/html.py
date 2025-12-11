"""CHICTR HTML 文件解析工具模块

提供从 HTML 文件中解析提取临床试验详细信息的功能，
包括注册号、注册时间、联系人信息、研究信息等各种字段。
参考 Java 代码 CTRParseHelper.java 实现。
"""

import json
import re
from datetime import datetime
from typing import Dict, List, Optional

from selectolax.parser import HTMLParser


def _get_try_datetime(value: str) -> Optional[str]:
    """尝试将字符串转换为日期时间格式（YYYY-MM-DD）

    Args:
        value: 日期字符串

    Returns:
        Optional[str]: 格式化的日期字符串，如果失败返回 None
    """
    if not value or not value.strip():
        return None
    try:
        # 尝试解析 ISO 日期格式
        dt = datetime.strptime(value.strip(), "%Y-%m-%d")
        return dt.strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        return None


def _get_text_from_selector(tree: HTMLParser, selector: str) -> str:
    """从 HTML 树中提取文本内容

    Args:
        tree: HTMLParser 对象
        selector: CSS 选择器

    Returns:
        str: 提取的文本内容，如果未找到则返回空字符串
    """
    try:
        node = tree.css_first(selector)
        if node:
            text = node.text(strip=True)
            return text if text else ""
        return ""
    except Exception:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
        return ""


def _get_text_list_from_selector(tree: HTMLParser, selector: str) -> List[str]:
    """从 HTML 树中提取多个文本内容

    Args:
        tree: HTMLParser 对象
        selector: CSS 选择器

    Returns:
        List[str]: 提取的文本内容列表
    """
    try:
        nodes = tree.css(selector)
        return [node.text(strip=True) for node in nodes if node.text(strip=True)]
    except Exception:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
        return []


# TODO #21: 函数职责不清 - 拆分为更小的函数，单一职责（解析不同部分的数据）
def parse_from_html(html_content: str) -> Dict:
    """从 HTML 内容中解析临床试验详细信息

    Args:
        html_content: HTML 文件内容

    Returns:
        Dict: 解析后的数据字典，包含所有字段
    """
    tree = HTMLParser(html_content)
    data = {}

    # 注册号
    registration_number = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(3) > table > tbody > tr:nth-of-type(1) > td:nth-of-type(2)",
    )
    data["registration_number"] = registration_number.strip()

    # 最近更新日期
    last_refreshed_date = _get_text_from_selector(tree, "td.splaceTen")
    data["last_refreshed_date"] = _get_try_datetime(last_refreshed_date)

    # 注册时间
    registration_date = _get_text_from_selector(tree, "td.splaceTen1")
    data["registration_date"] = _get_try_datetime(registration_date)

    # 注册号状态（中文和英文）
    registration_status = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(3) > table > tbody > tr:nth-of-type(4) > td:nth-of-type(2) > p",
    )
    data["registration_status"] = registration_status.strip()

    registration_status_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(3) > table > tbody > tr:nth-of-type(5) > td:nth-of-type(2) > p",
    )
    data["registration_status_en"] = registration_status_en.strip()

    # 注册题目（中文和英文）
    public_title = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(3) > table > tbody > tr:nth-of-type(6) > td:nth-of-type(2)",
    )
    data["public_title"] = public_title.strip()

    public_title_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(3) > table > tbody > tr:nth-of-type(7) > td:nth-of-type(2)",
    )
    data["public_title_en"] = public_title_en.strip()

    # 注册题目简写（中文和英文）
    english_acronym = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(3) > table > tbody > tr:nth-of-type(8) > td:nth-of-type(2)",
    )
    data["english_acronym"] = english_acronym.strip()

    english_acronym_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(3) > table > tbody > tr:nth-of-type(9) > td:nth-of-type(2)",
    )
    data["english_acronym_en"] = english_acronym_en.strip()

    # 研究课题的正式科学名称（中文和英文）
    scientific_title = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(3) > table > tbody > tr:nth-of-type(10) > td:nth-of-type(2) > p",
    )
    data["scientific_title"] = scientific_title.strip()

    scientific_title_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(3) > table > tbody > tr:nth-of-type(11) > td:nth-of-type(2) > p",
    )
    data["scientific_title_en"] = scientific_title_en.strip()

    # 研究课题代号(代码)
    study_subject_id = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(3) > table > tbody > tr:nth-of-type(12) > td:nth-of-type(2)",
    )
    data["study_subject_id"] = study_subject_id.strip()

    # 申请注册联系人（中文和英文）
    applicant = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(1) > td:nth-of-type(2) > p",
    )
    data["applicant"] = applicant.strip()

    applicant_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(2) > td:nth-of-type(2) > p",
    )
    data["applicant_en"] = applicant_en.strip()

    # 研究负责人（中文和英文）
    study_leader = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(1) > td:nth-of-type(4) > p",
    )
    data["study_leader"] = study_leader.strip()

    study_leader_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(3) > td:nth-of-type(4)",
    )
    data["study_leader_en"] = study_leader_en.strip()

    # 申请注册联系人电话
    applicant_phone = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(3) > td:nth-of-type(2)",
    )
    data["applicant_phone"] = applicant_phone.strip()

    # 研究负责人电话
    study_leader_phone = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(3) > td:nth-of-type(4)",
    )
    data["study_leader_phone"] = study_leader_phone.strip()

    # 申请注册联系人传真
    applicant_fax = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(4) > td:nth-of-type(2)",
    )
    data["applicant_fax"] = applicant_fax.strip()

    # 研究负责人传真
    study_leader_fax = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(4) > td:nth-of-type(4)",
    )
    data["study_leader_fax"] = study_leader_fax.strip()

    # 申请注册联系人电子邮件
    applicant_email = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(5) > td:nth-of-type(2)",
    )
    data["applicant_email"] = applicant_email.strip()

    # 研究负责人电子邮件
    study_leader_email = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(5) > td:nth-of-type(4)",
    )
    data["study_leader_email"] = study_leader_email.strip()

    # 申请单位网址(自愿提供)
    applicant_website = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(6) > td:nth-of-type(2)",
    )
    data["applicant_website"] = applicant_website.strip()

    # 研究负责人网址(自愿提供)
    study_leader_website = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(6) > td:nth-of-type(4)",
    )
    data["study_leader_website"] = study_leader_website.strip()

    # 申请注册联系人通讯地址（中文和英文）
    applicant_address = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(7) > td:nth-of-type(2) > p",
    )
    data["applicant_address"] = applicant_address.strip()

    applicant_address_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(8) > td:nth-of-type(2) > p",
    )
    data["applicant_address_en"] = applicant_address_en.strip()

    # 研究负责人通讯地址（中文和英文）
    study_leader_address = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(7) > td:nth-of-type(4) > p",
    )
    data["study_leader_address"] = study_leader_address.strip()

    study_leader_address_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(8) > td:nth-of-type(4) > p",
    )
    data["study_leader_address_en"] = study_leader_address_en.strip()

    # 申请注册联系人邮政编码
    applicant_postcode = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(9) > td:nth-of-type(2)",
    )
    data["applicant_postcode"] = applicant_postcode.strip()

    # 研究负责人邮政编码
    study_leader_postcode = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(9) > td:nth-of-type(4)",
    )
    data["study_leader_postcode"] = study_leader_postcode.strip()

    # 申请人所在单位（中文和英文）
    applicant_institution = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(10) > td:nth-of-type(2) > p",
    )
    data["applicant_institution"] = applicant_institution.strip()

    applicant_institution_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(11) > td:nth-of-type(2) > p",
    )
    data["applicant_institution_en"] = applicant_institution_en.strip()

    # 研究负责人所在单位（中文和英文）
    leader_affiliation = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(12) > td:nth-of-type(2) > p",
    )
    data["leader_affiliation"] = leader_affiliation.strip()

    leader_affiliation_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(4) > table > tbody > tr:nth-of-type(13) > td:nth-of-type(2) > p",
    )
    data["leader_affiliation_en"] = leader_affiliation_en.strip()

    # 是否获伦理委员会批准（中文和英文）
    ethic_committee_approved = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(5) > table > tbody:nth-of-type(1) > tr:nth-of-type(1) > td:nth-of-type(2) > p",
    )
    data["ethic_committee_approved"] = ethic_committee_approved.strip()

    ethic_committee_approved_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(5) > table > tbody:nth-of-type(1) > tr:nth-of-type(2) > td:nth-of-type(2) > p",
    )
    data["ethic_committee_approved_en"] = ethic_committee_approved_en.strip()

    # 伦理委员会批件文号
    ethic_committee_no = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(5) > table > tbody:nth-of-type(2) > tr:nth-of-type(1) > td:nth-of-type(2)",
    )
    data["ethic_committee_no"] = ethic_committee_no.strip()

    # 伦理委员会批件附件
    ethic_committee_file = _get_text_from_selector(tree, "a.getview")
    data["ethic_committee_file"] = ethic_committee_file.strip()

    # 批准本研究的伦理委员会名称（中文和英文）
    ethic_committee_name = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(5) > table > tbody:nth-of-type(2) > tr:nth-of-type(2) > td:nth-of-type(2) > p",
    )
    data["ethic_committee_name"] = ethic_committee_name.strip()

    ethic_committee_name_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(5) > table > tbody:nth-of-type(2) > tr:nth-of-type(3) > td:nth-of-type(2) > p",
    )
    data["ethic_committee_name_en"] = ethic_committee_name_en.strip()

    # 伦理委员会批准日期
    ethic_committee_approval_date = _get_text_from_selector(tree, "td.splaceTen2")
    data["ethic_committee_approval_date"] = _get_try_datetime(
        ethic_committee_approval_date
    )

    # 伦理委员会联系人（中文和英文）
    ethic_committee_contact_name = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(5) > table > tbody:nth-of-type(2) > tr:nth-of-type(5) > td:nth-of-type(2) > p",
    )
    data["ethic_committee_contact_name"] = ethic_committee_contact_name.strip()

    ethic_committee_contact_name_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(5) > table > tbody:nth-of-type(2) > tr:nth-of-type(6) > td:nth-of-type(2) > p",
    )
    data["ethic_committee_contact_name_en"] = ethic_committee_contact_name_en.strip()

    # 伦理委员会联系地址（中文和英文）
    ethic_committee_contact_address = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(5) > table > tbody:nth-of-type(2) > tr:nth-of-type(7) > td:nth-of-type(2) > p",
    )
    data["ethic_committee_contact_address"] = ethic_committee_contact_address.strip()

    ethic_committee_contact_address_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(5) > table > tbody:nth-of-type(2) > tr:nth-of-type(8) > td:nth-of-type(2) > p",
    )
    data["ethic_committee_contact_address_en"] = (
        ethic_committee_contact_address_en.strip()
    )

    # 伦理委员会联系人电话
    ethic_committee_contact_phone = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(5) > table > tbody:nth-of-type(2) > tr:nth-of-type(9) > td:nth-of-type(2)",
    )
    data["ethic_committee_contact_phone"] = ethic_committee_contact_phone.strip()

    # 伦理委员会联系人邮箱
    ethic_committee_contact_email = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(5) > table > tbody:nth-of-type(2) > tr:nth-of-type(9) > td:nth-of-type(4)",
    )
    data["ethic_committee_contact_email"] = ethic_committee_contact_email.strip()

    # 研究实施负责（组长）单位（中文和英文）
    primary_sponsor = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(1) > td:nth-of-type(2) > p",
    )
    data["primary_sponsor"] = primary_sponsor.strip()

    primary_sponsor_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(2) > td:nth-of-type(2) > p",
    )
    data["primary_sponsor_en"] = primary_sponsor_en.strip()

    # 研究实施负责（组长）单位地址（中文和英文）
    primary_sponsor_address = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(3) > td:nth-of-type(2)",
    )
    data["primary_sponsor_address"] = primary_sponsor_address.strip()

    primary_sponsor_address_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(4) > td:nth-of-type(2) > p",
    )
    data["primary_sponsor_address_en"] = primary_sponsor_address_en.strip()

    # 试验主办单位（JSON 格式，需要解析表格）
    try:
        secondary_sponsor_elements = tree.css(
            "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(5) > td:nth-of-type(2) > table > tbody"
        )
        if secondary_sponsor_elements:
            secondary_sponsor_data = {}
            table = secondary_sponsor_elements[0]
            country = _get_text_from_selector(
                HTMLParser(str(table.html)), "tr:nth-of-type(1) > td:nth-of-type(2) > p"
            )
            country_en = _get_text_from_selector(
                HTMLParser(str(table.html)), "tr:nth-of-type(2) > td:nth-of-type(2) > p"
            )
            province = _get_text_from_selector(
                HTMLParser(str(table.html)), "tr:nth-of-type(1) > td:nth-of-type(4)"
            )
            province_en = _get_text_from_selector(
                HTMLParser(str(table.html)), "tr:nth-of-type(2) > td:nth-of-type(4) > p"
            )
            city = _get_text_from_selector(
                HTMLParser(str(table.html)), "tr:nth-of-type(1) > td:nth-of-type(6)"
            )
            city_en = _get_text_from_selector(
                HTMLParser(str(table.html)), "tr:nth-of-type(1) > td:nth-of-type(6)"
            )
            institution_hospital = _get_text_from_selector(
                HTMLParser(str(table.html)), "tr:nth-of-type(3) > td:nth-of-type(2) > p"
            )
            institution_hospital_en = _get_text_from_selector(
                HTMLParser(str(table.html)), "tr:nth-of-type(4) > td:nth-of-type(2) > p"
            )
            address = _get_text_from_selector(
                HTMLParser(str(table.html)), "tr:nth-of-type(3) > td:nth-of-type(4) > p"
            )
            address_en = _get_text_from_selector(
                HTMLParser(str(table.html)), "tr:nth-of-type(4) > td:nth-of-type(4) > p"
            )

            secondary_sponsor_data = {
                "country": country.strip(),
                "country_en": country_en.strip(),
                "province": province.strip(),
                "province_en": province_en.strip(),
                "city": city.strip(),
                "city_en": city_en.strip(),
                "institution_hospital": institution_hospital.strip(),
                "institution_hospital_en": institution_hospital_en.strip(),
                "address": address.strip(),
                "address_en": address_en.strip(),
            }
            data["secondary_sponsor"] = json.dumps(
                secondary_sponsor_data, ensure_ascii=False
            )
        else:
            data["secondary_sponsor"] = ""
    except Exception:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型（AttributeError, KeyError等）
        data["secondary_sponsor"] = ""

    # 经费或物资来源（中文和英文）
    funding_source = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(6) > td:nth-of-type(2) > p",
    )
    data["funding_source"] = funding_source.strip()

    funding_source_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(7) > td:nth-of-type(2) > p",
    )
    data["funding_source_en"] = funding_source_en.strip()

    # 研究疾病（中文和英文）
    target_disease = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(8) > td:nth-of-type(2) > p",
    )
    data["target_disease"] = target_disease.strip()

    target_disease_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(9) > td:nth-of-type(2) > p",
    )
    data["target_disease_en"] = target_disease_en.strip()

    # 研究疾病代码（中文和英文）
    target_disease_code = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(10) > td:nth-of-type(2)",
    )
    data["target_disease_code"] = target_disease_code.strip()

    target_disease_code_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(11) > td:nth-of-type(2)",
    )
    data["target_disease_code_en"] = target_disease_code_en.strip()

    # 研究类型（中文和英文）
    study_type = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(12) > td:nth-of-type(2) > p",
    )
    data["study_type"] = study_type.strip()

    study_type_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(13) > td:nth-of-type(2) > p",
    )
    data["study_type_en"] = study_type_en.strip()

    # 研究所处阶段（中文和英文）
    study_phase = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(14) > td:nth-of-type(2)",
    )
    data["study_phase"] = study_phase.strip()

    study_phase_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(15) > td:nth-of-type(2) > p",
    )
    data["study_phase_en"] = study_phase_en.strip()

    # 研究设计（中文和英文）
    study_design = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(16) > td:nth-of-type(2) > p",
    )
    data["study_design"] = study_design.strip()

    study_design_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(17) > td:nth-of-type(2) > p",
    )
    data["study_design_en"] = study_design_en.strip()

    # 研究目的（中文和英文）
    study_objectives = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(18) > td:nth-of-type(2) > p",
    )
    data["study_objectives"] = study_objectives.strip()

    study_objectives_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(19) > td:nth-of-type(2) > p",
    )
    data["study_objectives_en"] = study_objectives_en.strip()

    # 物成份或治疗方案详述（中文和英文）
    treatment_description = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(20) > td:nth-of-type(2) > p",
    )
    data["treatment_description"] = treatment_description.strip()

    treatment_description_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(21) > td:nth-of-type(2)",
    )
    data["treatment_description_en"] = treatment_description_en.strip()

    # 纳入标准（中文和英文）
    inclusion_criteria = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(22) > td:nth-of-type(2) > p",
    )
    data["inclusion_criteria"] = inclusion_criteria.strip()

    inclusion_criteria_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(23) > td:nth-of-type(2) > p",
    )
    data["inclusion_criteria_en"] = inclusion_criteria_en.strip()

    # 排除标准（中文和英文）
    exclusion_criteria = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(24) > td:nth-of-type(2) > p",
    )
    data["exclusion_criteria"] = exclusion_criteria.strip()

    exclusion_criteria_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(6) > table:nth-of-type(1) > tbody > tr:nth-of-type(25) > td:nth-of-type(2) > p",
    )
    data["exclusion_criteria_en"] = exclusion_criteria_en.strip()

    # 研究实施时间（开始和结束）
    study_execution_start_time = _get_text_from_selector(tree, "span.splaceTen3")
    data["study_execution_start_time"] = _get_try_datetime(study_execution_start_time)

    study_execution_end_time = _get_text_from_selector(tree, "span.splaceTen4")
    data["study_execution_end_time"] = _get_try_datetime(study_execution_end_time)

    # 征募观察对象时间（开始和结束）
    recruiting_start_time = _get_text_from_selector(tree, "span.splaceTen5")
    data["recruiting_start_time"] = _get_try_datetime(recruiting_start_time)

    recruiting_end_time = _get_text_from_selector(tree, "span.splaceTen6")
    data["recruiting_end_time"] = _get_try_datetime(recruiting_end_time)

    # 干预措施（JSON 格式，需要解析多个表格）
    try:
        intervention_tables = tree.css(
            "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(7) > table > tbody > tr > td:nth-of-type(2) > table"
        )
        interventions = []
        for table in intervention_tables:
            table_tree = HTMLParser(str(table.html))
            intervention = {
                "group": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(1) > td:nth-of-type(2) > p"
                ).strip(),
                "group_en": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(2) > td:nth-of-type(2)"
                ).strip(),
                "sample_size": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(1) > td:nth-of-type(4)"
                ).strip(),
                "intervention": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(3) > td:nth-of-type(2) > p"
                ).strip(),
                "intervention_en": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(4) > td:nth-of-type(2) > p"
                ).strip(),
                "intervention_code": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(3) > td:nth-of-type(4)"
                ).strip(),
            }
            interventions.append(intervention)
        data["interventions"] = json.dumps(interventions, ensure_ascii=False)
    except Exception:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
        data["interventions"] = ""

    # 研究实施地点（JSON 格式，需要解析多个表格）
    try:
        location_tables = tree.css(
            "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(8) > table > tbody > tr > td:nth-of-type(2) > table"
        )
        recruitment_locations = []
        for table in location_tables:
            table_tree = HTMLParser(str(table.html))
            location = {
                "country": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(1) > td:nth-of-type(2)"
                ).strip(),
                "country_en": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(2) > td:nth-of-type(2) > p"
                ).strip(),
                "province": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(1) > td:nth-of-type(4)"
                ).strip(),
                "province_en": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(2) > td:nth-of-type(4) > p"
                ).strip(),
                "city": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(1) > td:nth-of-type(6)"
                ).strip(),
                "city_en": _get_text_from_selector(
                    table_tree,
                    "table > tbody > tr:nth-of-type(2) > td:nth-of-type(6) > p",
                ).strip(),
                "level": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(3) > td:nth-of-type(4)"
                ).strip(),
                "level_en": _get_text_from_selector(
                    table_tree,
                    "tbody > tr:nth-of-type(4) > td:nth-of-type(4) > p:nth-of-type(1)",
                ).strip(),
                "institution_hospital": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(3) > td:nth-of-type(2)"
                ).strip(),
                "institution_hospital_en": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(4) > td:nth-of-type(2) > p"
                ).strip(),
            }
            recruitment_locations.append(location)
        data["recruitment_locations"] = json.dumps(
            recruitment_locations, ensure_ascii=False
        )
    except Exception:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
        data["recruitment_locations"] = ""

    # 测量指标（JSON 格式，需要解析多个表格）
    try:
        outcome_tables = tree.css(
            "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(9) > table > tbody > tr > td:nth-of-type(2) > div > table"
        )
        outcomes = []
        for table in outcome_tables:
            table_tree = HTMLParser(str(table.html))
            outcome = {
                "outcome": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(1) > td:nth-of-type(2) > p"
                ).strip(),
                "outcome_en": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(2) > td:nth-of-type(2) > p"
                ).strip(),
                "type": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(1) > td:nth-of-type(4) > p"
                ).strip(),
                "type_en": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(2) > td:nth-of-type(4) > p"
                ).strip(),
                "measure_time_point": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(3) > td:nth-of-type(2) > p"
                ).strip(),
                "measure_time_point_en": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(4) > td:nth-of-type(2) > p"
                ).strip(),
                "measure_method": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(3) > td:nth-of-type(4) > p"
                ).strip(),
                "measure_method_en": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(4) > td:nth-of-type(4) > p"
                ).strip(),
            }
            outcomes.append(outcome)
        data["outcomes"] = json.dumps(outcomes, ensure_ascii=False)
    except Exception:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
        data["outcomes"] = ""

    # 采集人体标本（JSON 格式，需要解析多个表格）
    try:
        sample_tables = tree.css(
            "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(9) > table > tbody > tr > td:nth-of-type(2) > div > table"
        )
        samples = []
        for table in sample_tables:
            table_tree = HTMLParser(str(table.html))
            sample = {
                "sample_name": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(1) > td:nth-of-type(2) > p"
                ).strip(),
                "sample_name_en": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(2) > td:nth-of-type(2) > p"
                ).strip(),
                "tissue": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(1) > td:nth-of-type(4)"
                ).strip(),
                "tissue_en": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(2) > td:nth-of-type(4)"
                ).strip(),
                "fate_of_sample": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(3) > td:nth-of-type(2)"
                ).strip(),
                "fate_of_sample_en": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(4) > td:nth-of-type(2) > p"
                ).strip(),
                "note": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(3) > td:nth-of-type(4)"
                ).strip(),
                "note_en": _get_text_from_selector(
                    table_tree, "tbody > tr:nth-of-type(4) > td:nth-of-type(4)"
                ).strip(),
            }
            samples.append(sample)
        data["sample_collection"] = json.dumps(samples, ensure_ascii=False)
    except Exception:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型
        data["sample_collection"] = ""

    # 征募研究对象情况（中文和英文）
    recruiting_status = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(11) > table > tbody > tr:nth-of-type(1) > td:nth-of-type(2) > p:nth-of-type(1)",
    )
    data["recruiting_status"] = recruiting_status.strip()

    recruiting_status_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(11) > table > tbody > tr:nth-of-type(1) > td:nth-of-type(2) > p:nth-of-type(2)",
    )
    data["recruiting_status_en"] = recruiting_status_en.strip()

    # 年龄范围
    participant_age = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(11) > table > tbody > tr:nth-of-type(1) > td:nth-of-type(4) > table > tbody",
    )
    data["participant_age"] = participant_age.strip()

    # 性别
    gender = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(11) > table > tbody > tr:nth-of-type(2) > td:nth-of-type(2) > p",
    )
    data["gender"] = gender.strip()

    # 随机方法（中文和英文）
    randomization_method = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(11) > table > tbody > tr:nth-of-type(3) > td:nth-of-type(2) > p",
    )
    data["randomization_method"] = randomization_method.strip()

    randomization_method_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(11) > table > tbody > tr:nth-of-type(4) > td:nth-of-type(2) > p",
    )
    data["randomization_method_en"] = randomization_method_en.strip()

    # 是否公开试验完成后的统计结果
    result_publication = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(12) > table > tbody > tr > td:nth-of-type(2) > p",
    )
    data["result_publication"] = result_publication.strip()

    # 盲法（中文和英文）
    blinding = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(13) > table > tbody:nth-of-type(1) > tr:nth-of-type(1) > td:nth-of-type(2) > p",
    )
    data["blinding"] = blinding.strip()

    blinding_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(13) > table > tbody:nth-of-type(1) > tr:nth-of-type(2) > td:nth-of-type(2) > p",
    )
    data["blinding_en"] = blinding_en.strip()

    # 试验完成后的统计结果（中文和英文）
    final_results = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(13) > table > tbody:nth-of-type(1) > tr:nth-of-type(2) > td:nth-of-type(2) > p",
    )
    data["final_results"] = final_results.strip()

    final_results_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(13) > table > tbody:nth-of-type(2) > tr:nth-of-type(2) > td:nth-of-type(2) > p > label > a",
    )
    data["final_results_en"] = final_results_en.strip()

    # 是否共享原始数据
    ipd_sharing = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(14) > table > tbody > tr:nth-of-type(1) > td:nth-of-type(2) > p",
    )
    data["ipd_sharing"] = ipd_sharing.strip()

    # 共享原始数据的方式（中文和英文）
    ipd_sharing_method = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(14) > table > tbody > tr:nth-of-type(2) > td:nth-of-type(2) > p",
    )
    data["ipd_sharing_method"] = ipd_sharing_method.strip()

    ipd_sharing_method_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(14) > table > tbody > tr:nth-of-type(3) > td:nth-of-type(2) > p",
    )
    data["ipd_sharing_method_en"] = ipd_sharing_method_en.strip()

    # 数据采集和管理（中文和英文）
    data_management = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(14) > table > tbody > tr:nth-of-type(4) > td:nth-of-type(2) > p",
    )
    data["data_management"] = data_management.strip()

    data_management_en = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(14) > table > tbody > tr:nth-of-type(5) > td:nth-of-type(2) > p",
    )
    data["data_management_en"] = data_management_en.strip()

    # 数据与安全监察委员会（中文和英文）
    safety_committee_text = _get_text_from_selector(
        tree,
        "html > body > div:nth-of-type(1) > div > div:nth-of-type(3) > div:nth-of-type(14) > table > tbody > tr:nth-of-type(6) > td:nth-of-type(2) > p",
    )
    safety_parts = safety_committee_text.split("/")
    data["safety_committee"] = safety_parts[0].strip() if len(safety_parts) > 0 else ""
    data["safety_committee_en"] = (
        safety_parts[1].strip() if len(safety_parts) > 1 else ""
    )

    return data
