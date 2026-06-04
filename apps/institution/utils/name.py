"""机构名称相关工具：规范化、分类辅助函数。

共享的底层字符串函数已统一收敛到 ``common.str_utils``。
"""

from common.str_utils import (
    classify_name,
    collapse_whitespace,
    fullwidth_to_halfwidth,
    is_cn_and_parens_only,
    replace_symbols_with_space,
    to_lowercase,
    traditional_to_simplified,
)

__all__ = [
    "classify_name",
    "is_cn_and_parens_only",
    "normalize_name",
    "remove_trial_institution_terms",
]


def remove_trial_institution_terms(name: str) -> str:
    """移除机构名称中的常见噪声词。

    处理（按优先级从长到短）:
    - 药物临床试验机构
    - 临床试验机构

    Example:
        - ``"北京协和医院药物临床试验机构"`` -> ``"北京协和医院"``
    """
    s = (name or "").strip()
    if not s:
        return ""
    for term in ("药物临床试验机构", "临床试验机构"):
        s = s.replace(term, "")
    return s.strip()


def normalize_name(name: str) -> str:
    """规范化名称。

    流程: 繁转简 → 全角转半角 → 小写 → 符号替换空格 → 合并空白 → 噪声词移除。

    Example:
        - ``"臺北協和醫院（分院）"`` -> ``"台北协和医院"``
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
