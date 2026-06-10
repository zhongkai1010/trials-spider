"""无语言研究者名称清洗（none_lang_cleansing worker 专用）。

对外暴露:
- ``clean_none_lang_name``：统一写回空字符串
"""

from __future__ import annotations


def clean_none_lang_name(text: str) -> str:
    """NONE_LANG 研究者名称清洗统一入口。

    说明:
    - 供 ``9_none_lang_cleansing`` worker 批量更新 ``clean_name`` 时调用。
    - 无语言记录不保留原始文本，统一写为空字符串。

    Args:
        text: 输入名称（当前实现忽略具体取值）。

    Returns:
        空字符串 ``""``。
    """
    _ = text
    return ""
