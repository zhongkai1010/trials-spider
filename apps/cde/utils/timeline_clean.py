"""CDE 时间线 aliases 匹配辅助."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def resolve_clean_name_from_alias(
    raw_name: str | None,
    alias_index: Mapping[str, dict[str, Any]],
) -> str:
    """按原始名称在 aliases 索引中查找，返回标准 clean_name 或空字符串."""
    name = (raw_name or "").strip()
    if not name:
        return ""
    standard_row = alias_index.get(name)
    if not standard_row:
        return ""
    return str(standard_row.get("clean_name") or "").strip()
