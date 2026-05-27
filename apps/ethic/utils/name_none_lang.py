"""无语言信息名称清洗辅助函数.

提供无语言信息伦理委员会名称的规则化清洗逻辑, 供 6_none_lang_cleansing worker 调用.
"""

from __future__ import annotations


def clean_none_lang_name(text: str | None) -> str:
    """无语言信息伦理委员会名称清洗统一入口.

    Args:
        text: 待清洗的原始名称（可能为 None 或空字符串）。

    Returns:
        清洗后的名称字符串；若输入为空则返回空字符串。

    TODO: 后续补充具体清洗逻辑。
    """
    if not text:
        return ""
    return text.strip()
