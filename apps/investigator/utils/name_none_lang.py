"""无语言研究者名称清洗（none_lang_cleansing worker 专用）。

对外暴露:
- ``clean_none_lang_name``：统一写回值
- ``NONE_LANG_NA_VALUE``：无语言记录的固定占位值
"""

from __future__ import annotations

NONE_LANG_NA_VALUE = "N/A"
"""无语言研究者 clean_name 的固定占位值。"""


def clean_none_lang_name(text: str) -> str:
    """NONE_LANG 研究者名称清洗统一入口。

    说明:
    - 供 ``9_none_lang_cleansing`` worker 批量更新 ``clean_name`` 时调用。
    - 无语言记录不保留原始文本，统一写为 ``N/A``。

    Args:
        text: 输入名称（当前实现忽略具体取值）。

    Returns:
        固定值 ``N/A``。
    """
    _ = text
    return NONE_LANG_NA_VALUE
