"""CN_ENG_MIXED 英文类清洗（无汉字、含拉丁字母路径）。

供 ``name_cn_eng_mixed.clean_cn_eng_mixed_name`` 路由调用。
"""

from __future__ import annotations


def clean_en_name(original: str, text: str) -> str:
    """英文类清洗入口（无汉字、含拉丁字母）。

    Args:
        original: 调用方传入的原始字符串。
        text: 去首尾空白后的工作副本。

    Returns:
        清洗结果；当前默认原样返回 ``original``。
    """
    _ = text
    return original
