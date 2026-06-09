"""机构名称规范化工具。"""

from __future__ import annotations

import unicodedata

from common.str_utils import (
    collapse_whitespace,
    fullwidth_to_halfwidth,
    replace_symbols_with_space,
    to_lowercase,
    traditional_to_simplified,
)

__all__ = ["normalize_name"]


def _replace_institution_name_symbols(text: str) -> str:
    """机构名专用符号替换（在通用符号转空格之前执行）。"""
    text = text.replace("\u2019", "'")
    text = text.replace("\u201c", "")
    text = text.replace("\u201d", "")
    text = text.replace("\u2170", "I")
    text = text.replace("\u25cb", "\u3007")
    return text


def _strip_latin_accents(text: str) -> str:
    """拉丁变音/附加符号脱敏（如 ü→u、ç→c、á→a）。"""
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def normalize_name(name: str) -> str:
    """规范化机构名称。

    流程: 繁转简 → 全角转半角 → 专用符号替换 → 小写 → 拉丁脱敏 →
    符号替换空格 → 合并空白。

    Example:
        - ``"臺北協和醫院（分院）"`` -> ``"台北协和医院"``
    """
    if not name:
        return ""
    text = traditional_to_simplified(name)
    text = fullwidth_to_halfwidth(text)
    text = _replace_institution_name_symbols(text)
    text = to_lowercase(text)
    text = _strip_latin_accents(text)
    text = replace_symbols_with_space(text)
    text = collapse_whitespace(text)
    text = " ".join(text.split())
    return text
