"""中英混合研究者名称清洗（cn_eng_mixed_cleansing worker 专用）。

对外仅暴露 ``clean_cn_eng_mixed_name``：去掉英文、数字及括号尾缀，并移除全部空白。
"""

from __future__ import annotations

import re

_ASCII_LETTERS_RE = re.compile(r"[A-Za-z]")
_ASCII_DIGITS_RE = re.compile(r"[0-9\uFF10-\uFF19]")


def _remove_ascii_letters(text: str) -> str:
    """删除半角英文字母（A-Z / a-z）。

    Args:
        text: 输入字符串。

    Returns:
        删除英文字母后的字符串。
    """
    return _ASCII_LETTERS_RE.sub("", text or "")


def _remove_ascii_digits(text: str) -> str:
    """删除阿拉伯数字（半角 0-9 与全角 ０-９）。

    Args:
        text: 输入字符串。

    Returns:
        删除数字后的字符串。
    """
    return _ASCII_DIGITS_RE.sub("", text or "")


def _strip_bracket_suffix(text: str) -> str:
    """去掉括号包裹或括号后的英文/数字尾缀。

    规则:
    - 以 ``(`` / ``（`` 开头时，去掉最外层括号。
    - 否则在第一个半角/全角左括号处截断，保留前缀。

    示例:
        - ``"肖英莲(pi)"`` -> ``"肖英莲"``
        - ``"(张三)"`` -> ``"张三"``

    Args:
        text: 输入字符串。

    Returns:
        截断或去括号后的字符串。
    """
    s = (text or "").strip()
    if not s:
        return ""
    if s.startswith("("):
        return s[1:].rstrip(")").strip()
    if s.startswith("（"):
        return s[1:].rstrip("）").strip()
    s = s.split("(", 1)[0]
    return s.split("（", 1)[0].strip()


def clean_cn_eng_mixed_name(text: str | None) -> str:
    """中英混合研究者名清洗统一入口。

    说明:
    - 供 ``6_cn_eng_mixed_cleansing`` worker 写回 ``clean_name`` 前调用。
    - 处理顺序：去英文字母 → 去数字 → 括号特例截断 → 去掉全部空白。

    示例:
        - ``"肖英莲 (组长单位pi)"`` -> ``"肖英莲"``
        - ``"张三123"`` -> ``"张三"``

    Args:
        text: 待清洗名称，通常为已规范化的 clean_name；``None`` 时返回空串。

    Returns:
        清洗后的中文研究者名。
    """
    if text is None:
        return ""
    s = _remove_ascii_letters(str(text).strip())
    s = _remove_ascii_digits(s)
    s = _strip_bracket_suffix(s)
    return "".join(s.split()).strip()
