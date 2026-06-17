import json
from typing import Any

import orjson


def loads_json_array_dict_items(raw: str | bytes | None) -> list[dict[str, Any]]:
    """将单元格中的 JSON 数组解析为 ``dict`` 列表（非 ``dict`` 元素丢弃）。

    适用于 SQLite TEXT 中存放的 ``[{...}, ...]``（如 ``ethics_committee_info``、``test_drug``）。

    Args:
        raw: 数据库单元格，可为 str、bytes 或 None。

    Returns:
        JSON 为数组时返回其中 ``dict`` 项；解析失败、非数组或空输入时返回空列表。
    """
    if raw is None:
        return []
    if isinstance(raw, bytes):
        payload = raw.strip()
        if not payload:
            return []
    else:
        s = str(raw).strip()
        if not s:
            return []
        payload = s.encode("utf-8")
    try:
        data = orjson.loads(payload)
    except (orjson.JSONDecodeError, ValueError, TypeError):
        return []
    if not isinstance(data, list):
        return []
    return [el for el in data if isinstance(el, dict)]


def loads_json_string_list(raw: object) -> list[str]:
    """将 JSON 字符串数组（``list[str]``）解析为去空白后的字符串列表。

    适用于数据库 TEXT 字段中存放的 ``["别名1", "别名2"]``；非 ``str`` 元素丢弃。

    Args:
        raw: 数据库单元格或 JSON 字符串；``None``、空串、解析失败或非数组时返回空列表。

    Returns:
        解析成功且为数组时，返回非空字符串项列表（保持原顺序）。
    """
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
    for item in parsed:
        if not isinstance(item, str):
            continue
        text = item.strip()
        if text:
            result.append(text)
    return result


def normalize_string_list(items: list[str]) -> list[str]:
    """去空白、去重（保持首次出现顺序），返回干净的字符串列表。"""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        text = (item or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result


def _loads_aliases_json_lenient(existing_json: str | None) -> list[str]:
    """宽松解析 aliases JSON：兼容非法 JSON 或非数组内容。"""
    if not existing_json:
        return []
    try:
        data = json.loads(existing_json)
        if isinstance(data, list):
            return [str(x).strip() for x in data if str(x).strip()]
        text = str(data).strip()
        return [text] if text else []
    except Exception:
        text = str(existing_json).strip()
        return [text] if text else []


def merge_aliases_cn_json(existing_json: str | None, new_alias: str) -> str:
    """合并 aliases（JSON 数组字符串），去重且保持顺序。

    - ``existing_json`` 为空则初始化为 ``[new_alias]``
    - ``existing_json`` 非法/非数组时，兜底当作单个字符串别名
    """
    alias = (new_alias or "").strip()
    if not alias:
        return existing_json or json.dumps([], ensure_ascii=False)

    merged = normalize_string_list([*_loads_aliases_json_lenient(existing_json), alias])
    return json.dumps(merged, ensure_ascii=False)


def merge_aliases_cn_batch(existing_json: str | None, additions: set[str]) -> str | None:
    """合并 aliases 增量，去重后按 (长度, 字典序) 排序。

    Args:
        existing_json: 现有 aliases JSON 字符串，None 视为空数组。
        additions: 待追加的名称集合。

    Returns:
        合并排序后的 JSON 字符串；无变化时返回原 JSON。
    """
    existing = loads_json_string_list(existing_json)
    existing_set = set(existing)
    to_add = {name.strip() for name in additions if name.strip() and name.strip() not in existing_set}
    if not to_add:
        return existing_json if existing_json is not None else json.dumps([], ensure_ascii=False)
    merged = sorted(existing_set | to_add, key=lambda x: (len(x), x))
    return json.dumps(merged, ensure_ascii=False)
