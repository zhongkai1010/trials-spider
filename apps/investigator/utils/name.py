"""研究者名称基础规范化（繁简、全半角、噪声词等）。

各 worker 专用清洗逻辑见 ``name_normalize``、``name_cn_eng_mixed`` 等子模块。
"""

from common.str_utils import (
    collapse_whitespace,
    fullwidth_to_halfwidth,
    replace_symbols_with_space,
    to_lowercase,
    traditional_to_simplified,
)


def remove_trial_institution_terms(name: str) -> str:
    """移除名称中的常见噪声词（研究者场景可配置词表）。

    Example:
        - 若词表含 ``"导师"``：``"张三导师"`` -> ``"张三"``
    """
    s = (name or "").strip()
    if not s:
        return ""
    for term in (
        "中西医结合临床硕士学位",
        "临床医学学士学士",
        "传染病和流行病学",
        "生物医学工程博士",
        "精神医学专业博士",
        " 药物分析博士",
        "外科学医学博士",
        "心血管内科博士",
        "中医内科硕士",
        "临床医学学士",
        "公共卫生专业",
        "医学本科药学",
        "医学检验学士",
        "卫生事业管理",
        "循证医学博士",
        "流行病学硕士",
        "疾病控制硕士",
        "精神医学博士",
        "预防医学硕士",
        "中医学博士",
        "中药学博士",
        "中西医结合",
        "主要研究者",
        "全国协调人",
        "内外全科医",
        "副主任医师",
        "医院管理学",
        "国家协调者",
        "工程院院士",
        "统计学本科",
        "肿瘤学博士",
        "药代动力学",
        "麻醉学博士",
        "麻醉学硕士",
        "主任医师",
        "主任药师",
        "公共卫生",
        "医学博主",
        "医学博士",
        "医学本科",
        "大学本科",
        "指导老师",
        "疾病控制",
        "精神病学",
        "药学学士",
        "药学本科",
        "内科学",
        "副教授",
        "无学位",
        "研究生",
        "药理学",
        "中国",
        "医学",
        "博士",
        "学位",
        "学历",
        "导师",
        "教授",
        "学士",
        "本科",
        "硕士",
    ):
        s = s.replace(term, "")
    return s.strip()


def normalize_name(name: str) -> str:
    """规范化名称（与 institution 侧一致）。

    Example:
        - ``"臺北協和醫院"`` -> ``"台北协和医院"``
    """
    if not name:
        return ""
    text = traditional_to_simplified(name)
    text = fullwidth_to_halfwidth(text)
    text = to_lowercase(text)
    text = replace_symbols_with_space(text)
    text = collapse_whitespace(text)
    text = remove_trial_institution_terms(text)
    return text


