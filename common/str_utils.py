"""通用字符串/取值工具。"""

from typing import Optional


def val(s: Optional[str]) -> Optional[str]:
    """空字符串视为 None。"""
    if s is None:
        return None
    t = str(s).strip()
    return t if t else None


def prefer(new: Optional[str], old: Optional[str]) -> Optional[str]:
    """有值优先：新值非空则用新值，否则用旧值。"""
    return new if val(new) else old


def prefer_value(new: Optional[str], old: Optional[str]) -> Optional[str]:
    """有值优先：新值非空则用新值，否则用旧值。"""
    if new is not None and str(new).strip() != "":
        return new if isinstance(new, str) else str(new)
    return old


def escape_like(value: str) -> str:
    """转义 LIKE 模式中的特殊字符（%/_/\\）。"""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
