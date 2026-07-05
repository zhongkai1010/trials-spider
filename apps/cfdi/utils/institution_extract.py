"""CFDI 机构 JSON 解析辅助函数."""

from __future__ import annotations

import json
from typing import Any


def count_investigator_json_stats(json_data: str | None) -> tuple[int, int]:
    """
    统计研究者 JSON 中的专业总数与研究者总数。

    Args:
        json_data: ``registered_specialty_and_principal_investigator`` JSON 字符串。

    Returns:
        (专业总数, 研究者总数)
    """
    if not json_data or not json_data.strip():
        return 0, 0
    try:
        parsed = json.loads(json_data)
    except json.JSONDecodeError:
        return 0, 0
    if not isinstance(parsed, list):
        return 0, 0

    specialty_names: set[str] = set()
    investigator_count = 0
    for item in parsed:
        if not isinstance(item, dict):
            continue
        specialty_name = (item.get("专业名称") or "").strip()
        principal_investigator = (item.get("主要研究者") or "").strip()
        if not specialty_name or not principal_investigator:
            continue
        specialty_names.add(specialty_name)
        investigator_count += 1
    return len(specialty_names), investigator_count
