from __future__ import annotations

import json
from typing import Any

from common.database import SQLiteClient
from database.trials_standard_institutions import update_standard_aliases


def parse_aliases_json(raw: object) -> list[str]:
    """解析 trials_standard_institutions.aliases 字段的 JSON（list[str]），失败返回空列表。"""
    if raw is None or raw == "":
        return []
    s = str(raw).strip()
    if not s:
        return []
    try:
        parsed = json.loads(s)
    except Exception:
        return []
    if not isinstance(parsed, list):
        return []
    result: list[str] = []
    for a in parsed:
        if not isinstance(a, str):
            continue
        aa = a.strip()
        if aa:
            result.append(aa)
    return result


def normalize_aliases(aliases: list[str]) -> list[str]:
    """去空白、去重（保持首次出现顺序），返回干净的 aliases 列表。"""
    seen: set[str] = set()
    result: list[str] = []
    for a in aliases:
        aa = (a or "").strip()
        if not aa or aa in seen:
            continue
        seen.add(aa)
        result.append(aa)
    return result


def _to_int(x: object, default: int = 0) -> int:
    """
    将任意对象尽量转换为 int。

    - None：返回 default
    - bool：True/False -> 1/0
    - 其他：尝试 int(x)，失败则尝试 int(str(x).strip())
    """
    if x is None:
        return default
    if isinstance(x, bool):
        return 1 if x else 0
    try:
        return int(x)  # type: ignore[arg-type]
    except Exception:
        try:
            return int(str(x).strip() or default)
        except Exception:
            return default


def build_standard_alias_index(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """构建标准表 aliases 精确索引：alias -> 标准记录。"""
    index: dict[str, dict[str, Any]] = {}
    for row in rows or []:
        aliases = normalize_aliases(parse_aliases_json(row.get("aliases")))
        if not aliases:
            continue
        for alias in aliases:
            key = str(alias or "").strip()
            if key and key not in index:
                index[key] = dict(row)
    return index


def append_alias_to_standard(
    db: SQLiteClient,
    *,
    standard_row: dict[str, Any],
    alias_to_append: str,
) -> int:
    """把 clean_name 追加到标准表 aliases，存在则不更新。"""
    standard_id = int(standard_row.get("id") or 0)
    if standard_id <= 0:
        return 0

    aliases_old = normalize_aliases(parse_aliases_json(standard_row.get("aliases")))
    merged = normalize_aliases(list(aliases_old) + [alias_to_append])
    if merged == aliases_old:
        return 0
    merged_sorted = sorted(merged, key=lambda x: (len(str(x)), str(x)))
    update_standard_aliases(db, standard_id=standard_id, aliases_json=json.dumps(merged_sorted, ensure_ascii=False))
    return 1

