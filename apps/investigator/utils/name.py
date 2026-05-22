"""研究者名称相关工具：规范化、分类、中英混合清洗辅助函数。

共享的底层字符串函数已统一收敛到 ``common.str_utils``。
"""

import re

from common.str_utils import (
    classify_name,
    collapse_whitespace,
    fullwidth_to_halfwidth,
    is_cn_and_parens_only,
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


def remove_ascii_letters(text: str) -> str:
    """删除字符串中的英文字母（仅 A-Z / a-z）。

    Example:
        - ``"肖英莲 (组长单位pi)"`` -> ``"肖英莲 (组长单位)"``
    """
    s = "" if text is None else str(text)
    return re.sub(r"[A-Za-z]", "", s)


def remove_ascii_digits(text: str) -> str:
    """删除字符串中的阿拉伯数字（半角 0-9 与全角 ０-９）。

    Example:
        - ``"第3人民医院"`` -> ``"第人民医院"``
    """
    s = "" if text is None else str(text)
    return re.sub(r"[0-9\uFF10-\uFF19]", "", s)


def process_name_for_cn_eng_mixed_cleansing(clean_name: str) -> str:
    """cn_eng_mixed worker 对 clean_name 的二次处理。

    规则: 删除英文字母 → 删除数字 → strip。
    """
    s = remove_ascii_letters(clean_name)
    s = remove_ascii_digits(s)
    return s.strip()


_CLEAN_NAME_SPECIAL_SYMBOLS_RE = re.compile(
    "["
    "\u003f\uff1f"
    "\u003a\uff1a"
    "\u003b\uff1b"
    "\u0022\u201c\u201d\u301d\u301e\uff02"
    "\u0027\u2018\u2019\uff07\u201b"
    "\u2460-\u2473\u24ea"
    "]"
)


def strip_clean_name_special_symbols(text: str) -> str:
    """去掉名称中的常见杂符号（问号、冒号、分号、引号、带圈数字等）。

    Example:
        - ``"张?三：①"`` -> ``"张三"``
    """
    if not text:
        return ""
    return _CLEAN_NAME_SPECIAL_SYMBOLS_RE.sub("", text)


def remove_space_between_single_cn_chars(text: str) -> str:
    """若文本仅有一个空格且空格两侧都是单个中文字符，则去掉该空格。

    Example:
        - ``"张 三"`` -> ``"张三"``
    """
    s = (text or "").strip()
    if s.count(" ") != 1:
        return s
    if re.fullmatch(r"[\u4e00-\u9fff] [\u4e00-\u9fff]", s):
        return s.replace(" ", "")
    return s
