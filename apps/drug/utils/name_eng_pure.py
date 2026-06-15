"""纯英文药品名称清洗辅助函数.

提供纯英文药品名称的规则化清洗逻辑，供 ``6_eng_pure_cleansing`` worker 调用。

基于 ``trials_drug_name`` 表 ``category=eng_pure`` 约 6 万条 ``clean_name``
样本归纳规则，目标是从 INN/商品英文名中提取**可匹配的药品主体**（活性成分或
研发代号），去掉制剂尾部说明、重复拼接与无效占位符。

``eng_pure`` 经 ``normalize_name`` 后仅含拉丁字母与空白（及句点），
不含括号/数字；与申办方 ``company`` 模块不同，**不处理法人后缀**（inc/ltd 等）。

扩展方式：
- 每条清洗规则实现为一个独立函数：``rule_xxx(text: str) -> str``
- 在 ``clean_eng_pure_name`` 中按固定顺序显式调用
- 规则函数应保证：空输入返回 ``""``，非空输入返回处理后的字符串（不抛异常）

对外仅暴露 ``clean_eng_pure_name``；``rule_*`` 为单步规则，供审查与单测。

数据形态概览（normalize 后）:
    - 约 65% 单词 INN/代号，如 ``delgocitinib``、``risankizumab`` → 原样保留
    - 约 45% 含 ``na`` 等无效占位（源字段缺失）
    - 约 24% 带 ``tablets`` / ``injection`` 等英文剂型尾部
    - 极少数首尾重复拼接，如 ``icatibant acetate injection…`` 重复两次
"""

from __future__ import annotations

import re

from common.str_utils import collapse_whitespace

# 无效占位（normalize 后 ``N/A`` → ``na``）
_INVALID_PLACEHOLDERS: frozenset[str] = frozenset(
    {
        "na",
        "n/a",
        "tbd",
        "none",
        "null",
        "unknown",
        "nil",
        "not applicable",
        "pending",
        "tbc",
    }
)
# 英文制剂/剂型尾部（按长度降序迭代剥离）
_EN_FORMULATION_SUFFIXES: tuple[str, ...] = (
    " powder and solvent for solution for injection",
    " powder for solution for injection",
    " concentrate for solution for infusion",
    " solution for injection",
    " powder for inhalation",
    " for intravenous administration",
    " for intravenous infusion",
    " for intravenous injection",
    " for subcutaneous injection",
    " delayed release capsules",
    " delayed release tablets",
    " sustained release tablets",
    " extended release tablets",
    " inhalation aerosol",
    " chewing gum",
    " fine granules",
    " for suspension",
    " for injection",
    " delayed release",
    " sustained release",
    " extended release",
    " tablets live",
    " capsules live",
    " tablets",
    " tablet",
    " capsules",
    " capsule",
    " injection",
    " suspension",
    " solution",
    " vaccine",
    " granules",
    " aerosol",
    " inhalation",
    " ointment",
    " cream",
    " powder",
    " spray",
    " patch",
    " syrup",
    " gel",
)


def rule_strip_whitespace(text: str) -> str:
    """规则：去除首尾空白并折叠连续空白."""
    return collapse_whitespace(text)


def rule_clear_invalid_placeholders(text: str) -> str:
    """规则：清除 ``na`` / ``n/a`` 等无效占位.

    Example:
        - ``"na"`` -> ``""``
        - ``"delgocitinib"`` -> 不变
    """
    if not text:
        return ""
    if text.lower() in _INVALID_PLACEHOLDERS:
        return ""
    return text


def rule_clear_single_letter_noise(text: str) -> str:
    """规则：清除单字母无效残留（源字段截断噪声）.

    Example:
        - ``"a"`` -> ``""``
        - ``"lp"`` -> 不变（研发代号）
    """
    if not text:
        return ""
    if len(text) == 1 and "a" <= text <= "z":
        return ""
    return text


def rule_strip_exact_half_duplication(text: str) -> str:
    """规则：去掉首尾完全重复拼接的药名.

    Example:
        - ``"metformin hydrochloride metformin hydrochloride"`` -> ``"metformin hydrochloride"``
        - ``"risankizumab"`` -> 不变
    """
    if not text or len(text) < 8:
        return text

    half = len(text) // 2
    if text[:half] == text[half : half * 2]:
        return text[:half].strip()
    return text


def rule_strip_glued_duplication(text: str) -> str:
    """规则：去掉无空格重复拼接（如 ``icatibant acetate injection`` 紧连两次）.

    Example:
        - ``"icatibant acetate injectionicatibant acetate injection"``
          -> ``"icatibant acetate injection"``
    """
    if not text or len(text) < 20:
        return text

    half = len(text) // 2
    if text[:half] == text[half : half * 2]:
        return text[:half].strip()

    probe = min(20, len(text) // 3)
    if probe < 8:
        return text
    prefix = text[:probe]
    repeat_at = text.find(prefix, probe)
    if 0 < repeat_at < len(text) - probe:
        return text[:repeat_at].strip()
    return text


def rule_strip_trailing_placebo(text: str) -> str:
    """规则：去掉尾部 ``placebo`` 标记.

    Example:
        - ``"sangzhi mulberry twig alkaloids tablet placebo"``
          -> ``"sangzhi mulberry twig alkaloids tablet"``（剂型由制剂规则继续处理）
    """
    if not text:
        return ""
    lower = text.lower()
    if lower.endswith(" placebo"):
        return text[: -len(" placebo")].rstrip()
    return text


def rule_strip_trailing_english_formulation(text: str) -> str:
    """规则：去掉尾部英文制剂/剂型说明.

    Example:
        - ``"gemcitabine hydrochloride for injection"`` -> ``"gemcitabine hydrochloride"``
        - ``"obinutuzumab injection"`` -> ``"obinutuzumab"``
        - ``"escitalopram oxalate tablets"`` -> ``"escitalopram oxalate"``
        - ``"ezetimibe and simvastatin tablets"`` -> ``"ezetimibe and simvastatin"``
        - ``"delgocitinib"`` -> 不变
    """
    if not text:
        return ""
    result = text
    lower = result.lower()
    changed = True
    while changed:
        changed = False
        for suffix in _EN_FORMULATION_SUFFIXES:
            if lower.endswith(suffix):
                result = result[: -len(suffix)].rstrip(" ,;")
                lower = result.lower()
                changed = True
                break
    return result.strip()


def clean_eng_pure_name(text: str | None) -> str:
    """纯英文药品名称清洗统一入口.

    处理顺序:
        1. 去首尾空白
        2. 清除无效占位与单字母噪声
        3. 首尾重复 / 无空格重复拼接去重
        4. 去掉 ``placebo`` 标记
        5. 去掉英文制剂尾部说明

    Args:
        text: 待清洗的 clean_name（可能为 None 或仅空白）

    Returns:
        清洗后的名称；输入为空时返回空字符串

    Example:
        - ``"delgocitinib"`` -> 不变
        - ``"na"`` -> ``""``
        - ``"obinutuzumab injection"`` -> ``"obinutuzumab"``
        - ``"gemcitabine hydrochloride for injection"`` -> ``"gemcitabine hydrochloride"``
        - ``"icatibant acetate injectionicatibant acetate injection"``
          -> ``"icatibant acetate injection"``
        - ``None`` -> ``""``
    """
    if not text:
        return ""

    result = rule_strip_whitespace(text)
    if not result:
        return ""

    result = rule_clear_invalid_placeholders(result)
    if not result:
        return ""

    result = rule_clear_single_letter_noise(result)
    if not result:
        return ""

    result = rule_strip_glued_duplication(result)
    result = rule_strip_exact_half_duplication(result)
    result = rule_strip_trailing_placebo(result)
    result = rule_strip_trailing_english_formulation(result)

    return result if result else text.strip()
