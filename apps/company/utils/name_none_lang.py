"""无语言信息申办方名称清洗辅助函数."""

from __future__ import annotations


def clean_none_lang_name(text: str | None) -> str:
    """TODO: 后续补充具体清洗逻辑."""
    if not text:
        return ""
    return text.strip()
