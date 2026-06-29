"""无语言信息申办方名称清洗（none_lang_cleansing worker 专用）。

对外仅暴露 ``clean_none_lang_name``：统一写回空字符串。

说明:
- 供 ``7_none_lang_cleansing`` worker 批量更新 ``trials_company_event.clean_name`` 时调用。
- ``category=none_lang`` 记录不保留原始文本，便于后续人工处理或排除匹配。
"""

from __future__ import annotations


def clean_none_lang_name(text: str | None) -> str:
    """无语言申办方名称清洗统一入口。

    示例:
        - ``"N/A"`` -> ``""``
        - ``"---"`` -> ``""``
        - ``"123"`` -> ``""``
        - ``None`` -> ``""``

    Args:
        text: 输入名称（当前实现忽略具体取值）。

    Returns:
        空字符串 ``""``。
    """
    _ = text
    return ""
