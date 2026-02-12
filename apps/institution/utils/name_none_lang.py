"""NONE_LANG 名称清洗辅助函数。

提供无语言（既无中文也无英文/数字）名称的清洗逻辑，供 workers/7_none_lang_cleansing/task.py 调用。

注意：
- 目前先提供统一入口函数，暂时空实现（原样返回），便于后续逐步补充规则。
"""

from __future__ import annotations


def clean_none_lang_name(text: str) -> str:
    """NONE_LANG 名称清洗统一入口。

    Args:
        text: 输入的名称（通常为数据库中的 clean_name 字段）

    Returns:
        str: 清洗后的名称（当前版本原样返回）
    """
    return (text or "").strip()

