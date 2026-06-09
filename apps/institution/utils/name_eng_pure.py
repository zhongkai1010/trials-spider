"""ENG_PURE 名称清洗辅助函数。

提供纯英文机构名称的清洗逻辑，供 workers/6_eng_pure_cleansing/task.py 调用。

注意：
- 目前先提供统一入口函数，暂时空实现（原样返回），便于后续逐步补充规则。
"""

from __future__ import annotations

import re

_LEGAL_SUFFIX_RE = re.compile(
    r"(?:[,\s]+(?:"
    r"inc|incorporated|llc|ltd|limited|corp|corporation|co|company|"
    r"gmbh|ag|sa|sas|srl|spa|plc|pte|pty|bv|nv|oy|ab|as|aps|pc|pa"
    r"|eood|ood"
    r")\.?)+\s*$",
    re.IGNORECASE,
)
_BUSINESS_TAIL_RE = re.compile(
    r"\s+\b(?:dba|doing business as|formerly known as|formerly|fka|a division of)\b.*$",
    re.IGNORECASE,
)
_DEPARTMENT_TAIL_RE = re.compile(
    r"\s+\b(?:"
    r"department|dept|division|unit|ward|section|program|"
    r"clinical trial center|clinical trial centre|clinical trial site|"
    r"clinical trial unit|trial site|study site"
    r")\b.*$",
    re.IGNORECASE,
)
_SERVICE_TAIL_RE = re.compile(r"\s+\bservice\s+(?:of|de|d|di|for)\b.*$", re.IGNORECASE)
_TRAILING_PAREN_RE = re.compile(r"\s*\([^()]*\)\s*$")
_MULTI_SPACE_RE = re.compile(r"\s+")


def truncate_before_hospital(text: str) -> str:
    """按单词 hospital 截断，取前缀并保留 hospital（大小写不敏感）。

    用途：
    - 数据中有时会出现 "xxx hospital ..." 的后缀描述；此规则用于保留 hospital 之前的主体部分。

    示例：
    - "pku hospital (pumch)" -> "pku hospital"
    - "Beijing Hospital East" -> "Beijing Hospital"
    - "hospital" -> "hospital"  (hospital 在开头，不截断)
    - "hospital east" -> "hospital east"  (hospital 在开头，不截断)
    - "nice hospitalier clinic" -> "nice hospitalier clinic"  (hospital 作为单词不匹配，不截断)
    - "National Cancer Hospital branch" -> "National Cancer Hospital branch"  (national 开头，不截断)

    Args:
        text: 输入字符串

    Returns:
        str: 截断后的字符串
    """
    s = text or ""
    if not s:
        return ""

    # 屏蔽 national 开头的字符串：不截断，原样返回
    # 说明：部分名称以 National 开头时，hospital 后面信息可能仍属于主体，不宜裁剪
    if re.match(r"(?i)national\b", s.lstrip()):
        return s

    # 仅匹配独立单词 "hospital"，避免误命中 "hospitalier" 等更长单词
    m = re.search(r"\bhospital\b", s, flags=re.IGNORECASE)
    if not m:
        return s

    # 排除 hospital 开头的字符串：不截断，原样返回
    if m.start() == 0:
        return s

    # hospital 后面紧跟 of/de/di 等连接词时，后半段通常仍是主体名的一部分。
    # 示例："university hospital of aintree" -> "university hospital of aintree"
    tail = s[m.end() :].lstrip()
    if re.match(
        r"(?i)^(of|de|del|della|di|da|do|dos|das|for|cancer|medical|health|"
        r"heart|children|childrens|general|university)\b",
        tail,
    ):
        return s

    return s[: m.end()].rstrip()


def truncate_before_medical_center(text: str) -> str:
    """按关键词 "medical center" 截断，取前缀并保留该短语（大小写不敏感）。

    示例：
    - "UCSF Medical Center Department" -> "UCSF Medical Center"
    - "medical center" -> "medical center"

    Args:
        text: 输入字符串

    Returns:
        str: 截断后的字符串
    """
    s = text or ""
    if not s:
        return ""

    keyword = "medical center"
    lower = s.lower()
    idx = lower.find(keyword)
    if idx < 0:
        return s

    tail = s[idx + len(keyword) :].lstrip()
    if not tail:
        return s

    if re.match(
        r"(?i)^(department|dept|division|unit|ward|section|program|"
        r"clinical trial|trial site|study site|campus|general hospital|hospital|ppds)\b",
        tail,
    ):
        return s[: idx + len(keyword)].rstrip()
    return s


def truncate_if_trailing_inc(text: str) -> str:
    """仅当文本以 " inc" 结尾时截断并取前缀（匹配要求包含前置空格，大小写不敏感）。

    规则：
    - 以最后一次出现的 " inc" 为准；
    - 只有当 " inc" 后面没有任何字符时才截断（如 "... inc"）；
    - 若 " inc" 后仍有字符，则不截断并返回原字符串（避免误伤如 "incorporatedc"）。

    示例：
    - "Acme inc" -> "Acme inc"
    - "ACME INC" -> "ACME INC"
    - "ibluewater clinical research group incorporatedc"
      -> "ibluewater clinical research group incorporatedc"

    Args:
        text: 输入字符串

    Returns:
        str: 截断后的字符串
    """
    s = (text or "").strip()
    if not s:
        return ""

    keyword = " inc"  # 注意：包含前置空格
    lower = s.lower()
    idx = lower.rfind(keyword)
    if idx >= 0 and idx + len(keyword) == len(s):
        # 保留 " inc" 本身（与 hospital / medical center 规则一致）
        return s[: idx + len(keyword)].rstrip()
    return s


def normalize_eng_pure_spaces(text: str) -> str:
    """统一英文名称中的常见分隔符和空白。

    示例：
    - "amcr institute, inc." -> "amcr institute inc"
    - "abc   hospital" -> "abc hospital"

    Args:
        text: 输入字符串

    Returns:
        str: 规整空白后的字符串
    """
    s = (text or "").strip()
    s = s.replace("\u00a0", " ")
    s = re.sub(r"[，；;]+", " ", s)
    s = re.sub(r"\s*,\s*", " ", s)
    s = re.sub(r"\.(?=\s|$)", "", s)
    return _MULTI_SPACE_RE.sub(" ", s).strip()


def strip_business_tail(text: str) -> str:
    """去除 dba / formerly / fka 等工商说明尾巴。

    示例：
    - "mid ohio oncology hematology inc dba" -> "mid ohio oncology hematology inc"
    - "abc hospital formerly known as old hospital" -> "abc hospital"

    Args:
        text: 输入字符串

    Returns:
        str: 清理后的字符串
    """
    return _BUSINESS_TAIL_RE.sub("", text or "").strip()


def strip_department_tail(text: str) -> str:
    """去除科室、病区、研究点等尾部说明。

    示例：
    - "asan medical center department of endocrinology" -> "asan medical center"
    - "abc hospital clinical trial site" -> "abc hospital"

    Args:
        text: 输入字符串

    Returns:
        str: 清理后的字符串
    """
    s = _SERVICE_TAIL_RE.sub("", text or "").strip()
    return _DEPARTMENT_TAIL_RE.sub("", s).strip()


def strip_legal_suffix(text: str) -> str:
    """去除英文机构名末尾的法人或公司类型后缀。

    示例：
    - "amcr institute inc" -> "amcr institute"
    - "anaheim clinical trials llc" -> "anaheim clinical trials"

    Args:
        text: 输入字符串

    Returns:
        str: 清理后的字符串
    """
    s = (text or "").strip()
    while True:
        cleaned = _LEGAL_SUFFIX_RE.sub("", s).strip()
        if cleaned == s:
            return cleaned
        s = cleaned


def strip_trailing_parentheses(text: str) -> str:
    """去除末尾括号备注。

    示例：
    - "pku hospital (pumch)" -> "pku hospital"

    Args:
        text: 输入字符串

    Returns:
        str: 清理后的字符串
    """
    return _TRAILING_PAREN_RE.sub("", text or "").strip()


def remove_repeated_full_name(text: str) -> str:
    """去除完整名称连续重复一次的情况。

    示例：
    - "hospital universitario de la princesa hospital universitario de la princesa"
      -> "hospital universitario de la princesa"

    Args:
        text: 输入字符串

    Returns:
        str: 去重后的字符串
    """
    s = (text or "").strip()
    parts = s.split()
    if len(parts) < 4 or len(parts) % 2:
        return s

    half = len(parts) // 2
    if [item.lower() for item in parts[:half]] == [item.lower() for item in parts[half:]]:
        return " ".join(parts[:half])
    return s


def clean_eng_pure_name(text: str) -> str:
    """ENG_PURE 名称清洗统一入口。

    处理流程（按执行顺序）：
    1. 去除首尾空白
    2. 统一英文标点和空白
    3. 去除完整名称连续重复
    4. 去除 dba / formerly / fka 等工商说明尾巴
    5. 去除科室、病区、研究点等尾部说明
    6. 去除末尾括号备注
    7. 若包含 `hospital`，在首次出现处截断并保留 `hospital`
    8. 若包含 `medical center`，在首次出现处截断并保留该短语
    9. 去除法人或公司类型后缀

    注意：
    - 当前阶段只做确定性较强的规则化清理，后续可结合结果继续追加规则。

    Args:
        text: 输入的英文机构名称（通常为数据库中的 clean_name 字段）

    Returns:
        str: 清洗后的名称
    """
    # 1. 去除首尾空白
    s = (text or "").strip()
    # 2. 统一英文标点和空白
    s = normalize_eng_pure_spaces(s)
    # 3. 去除完整名称连续重复
    s = remove_repeated_full_name(s)
    # 4. 去除 dba / formerly / fka 等工商说明尾巴
    s = strip_business_tail(s)
    # 5. 去除科室、病区、研究点等尾部说明
    s = strip_department_tail(s)
    # 6. 去除末尾括号备注
    s = strip_trailing_parentheses(s)
    # 7. 若包含 `hospital`，在首次出现处截断并保留 `hospital`
    s = truncate_before_hospital(s)
    # 8. 若包含 `medical center`，在首次出现处截断并保留该短语
    s = truncate_before_medical_center(s)
    # 9. 保留原有 inc 结尾处理，再统一去除法人或公司类型后缀
    s = truncate_if_trailing_inc(s)
    s = strip_legal_suffix(s)
    # 10. 去除首尾空白
    return s.strip()
