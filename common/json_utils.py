import json
from typing import Any, Dict, List

import orjson


def loads_json_array_dict_items(raw: str | bytes | None) -> List[Dict[str, Any]]:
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


def merge_aliases_cn_json(existing_json: str | None, new_alias: str) -> str:
    """合并 aliases_cn（JSON 数组字符串），去重且保持顺序。

    - existing_json 为空则初始化为 [new_alias]
    - existing_json 非法/非数组时，兜底当作单个字符串别名
    """
    alias = (new_alias or "").strip()
    if not alias:
        return existing_json or json.dumps([], ensure_ascii=False)

    aliases: list[str] = []
    if existing_json:
        try:
            data = json.loads(existing_json)
            if isinstance(data, list):
                aliases.extend([str(x).strip() for x in data if str(x).strip()])
            else:
                s = str(data).strip()
                if s:
                    aliases.append(s)
        except Exception:
            s = str(existing_json).strip()
            if s:
                aliases.append(s)

    # 去重追加
    seen: set[str] = set(aliases)
    if alias not in seen:
        aliases.append(alias)

    return json.dumps(aliases, ensure_ascii=False)
