# -*- coding: utf-8 -*-
"""名称语言分类工具。"""

from __future__ import annotations

import re

__all__ = ["classify_name", "is_cn_and_parens_only"]

# CJK 统一汉字 + 表意数字「〇」(U+3007)，部队/医院编号常见
_CN_CHAR_CLASS = r"\u4e00-\u9fff\u3007"
_CN_PURE_RE = re.compile(rf"^[{_CN_CHAR_CLASS}]+$")
_ENG_PURE_RE = re.compile(r"^[a-zA-Z\s.]+$")
_HAS_CHINESE_RE = re.compile(rf"[{_CN_CHAR_CLASS}]")
_HAS_ENGLISH_RE = re.compile(r"[a-zA-Z]")


def is_cn_and_parens_only(text: str) -> bool:
    """判断文本是否仅由中文字符、括号（半角/全角）以及空白组成。

    Example:
        - ``"北京（协和）"`` -> ``True``
        - ``"北京A"`` -> ``False``
    """
    if not text:
        return False

    for ch in text:
        if ch.isspace():
            continue
        if "\u4e00" <= ch <= "\u9fff" or ch == "\u3007":
            continue
        if ch in ("(", ")", "\uff08", "\uff09"):
            continue
        return False

    return True


def _is_cn_pure_text(text: str) -> bool:
    """判断文本是否仅由 CJK 统一汉字及「〇」组成（不含空白、符号、字母、数字等）。

    Args:
        text: 待判断的名称字符串

    Returns:
        去首尾空白后全部为汉字或「〇」时返回 True，否则 False
    """
    stripped = text.strip()
    if not stripped:
        return False
    return _CN_PURE_RE.fullmatch(stripped) is not None


def _is_eng_pure_text(text: str) -> bool:
    """判断文本是否仅由拉丁字母、空白与英文句点组成（不含其他符号、数字等）。

    Args:
        text: 待判断的名称字符串

    Returns:
        去首尾空白后全部为字母、空白或 ``.``，且至少含一个字母时返回 True，否则 False
    """
    stripped = text.strip()
    if not stripped:
        return False
    if not _ENG_PURE_RE.fullmatch(stripped):
        return False
    return bool(re.search(r"[a-zA-Z]", stripped))


def classify_name(name: str) -> str:
    """根据名称字符组成进行语言分类，供后续清洗 worker 路由使用。

    分类结果写入 ``trials_*_name.category``（如 company / drug / ethic 等汇总表），
    后续 ``4_cn_eng_mixed_cleansing`` ~ ``7_none_lang_cleansing`` 等 worker
    按 ``category`` 选择不同的名称清洗策略。

    判定依据（按优先级）：

    1. **空名称** → ``none_lang``
    2. **同时含中文与英文** → ``cn_eng_mixed``
    3. **仅含中文**（CJK 统一汉字 ``\\u4e00-\\u9fff`` 及「〇」``\\u3007``，无拉丁字母）：
       - 去首尾空白后 **仅** 含上述字符 → ``cn_pure``
       - 否则（含数字、标点、括号等）→ ``cn_eng_mixed``
    4. **仅含英文**（无中文）：
       - 去首尾空白后 **仅** 含拉丁字母、空白与 ``.`` → ``eng_pure``
       - 否则（含数字、其他标点等）→ ``cn_eng_mixed``
    5. **既无中文也无英文** → ``none_lang``

    注意：

    - ``cn_pure`` 要求去首尾空白后 **仅** 汉字及「〇」；任一其他字符都归为 ``cn_eng_mixed``。
    - ``eng_pure`` 允许字母之间的空白与句点（如 ``Pfizer Inc.``）；含数字、其他标点仍归为 ``cn_eng_mixed``。
    - 本函数不做繁简转换、大小写归一或首尾空白裁剪，调用方需先规范化再分类。

    Args:
        name: 待分类的名称字符串；空串或仅空白视为 ``none_lang``。

    Returns:
        以下四类之一：

        - ``cn_pure``：纯中文名称（汉字及「〇」）
        - ``eng_pure``：纯英文名称（拉丁字母，可含空白与 ``.``）
        - ``cn_eng_mixed``：中英混排，或非纯中文/非纯英文成分
        - ``none_lang``：空名称、仅空白，或既无中文也无英文

    Example:
        - ``"北京协和医院"`` -> ``"cn_pure"``
        - ``"中国人民解放军第三〇二医院"`` -> ``"cn_pure"``（含「〇」）
        - ``"Pfizer"`` -> ``"eng_pure"``
        - ``"Globe Biomedical LLC"`` -> ``"eng_pure"``（字母 + 空白）
        - ``"Pfizer Inc."`` -> ``"eng_pure"``（字母 + 空白 + 句点）
        - ``"ABC123"`` -> ``"cn_eng_mixed"``（英文 + 数字）
        - ``"北京协和（分院）"`` -> ``"cn_eng_mixed"``（含括号）
        - ``"Company A 北京"`` -> ``"cn_eng_mixed"``（中英混排）
        - ``"3号车间"`` -> ``"cn_eng_mixed"``（中文 + 数字）
        - ``"---"`` -> ``"none_lang"``（无中英文字符）
        - ``"123"`` -> ``"none_lang"``
        - ``""`` -> ``"none_lang"``
    """
    if not name or not name.strip():
        return "none_lang"

    has_chinese = _HAS_CHINESE_RE.search(name) is not None
    has_english = _HAS_ENGLISH_RE.search(name) is not None

    if has_chinese and has_english:
        return "cn_eng_mixed"
    if has_chinese:
        if _is_cn_pure_text(name):
            return "cn_pure"
        return "cn_eng_mixed"
    if has_english:
        if _is_eng_pure_text(name):
            return "eng_pure"
        return "cn_eng_mixed"
    return "none_lang"
