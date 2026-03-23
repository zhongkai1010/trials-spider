from __future__ import annotations

import json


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

