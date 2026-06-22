"""aliases 展开行构建去重索引（alias -> 标准记录字段）."""

from __future__ import annotations

from typing import Any


def build_alias_index(alias_rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """由 alias 展开列表构建去重索引（同键保留首条）.

    Args:
        alias_rows: 含 ``alias`` 键的展开行列表

    Returns:
        alias -> 标准记录字段字典
    """
    alias_index: dict[str, dict[str, Any]] = {}
    for item in alias_rows:
        alias = str(item.get("alias") or "").strip()
        if not alias or alias in alias_index:
            continue
        alias_index[alias] = dict(item)
    return alias_index
