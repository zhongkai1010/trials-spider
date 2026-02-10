import json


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
