from apps.institution.utils.name import normalize_name


def split_name_to_aliases(institution_name: str) -> list[str]:
    """将机构名称中的 、（）() 替换为空格后按空格拆分，保留长度大于 4 个字符的片段。

    用于从原始名称中提取可能的别名片段。
    """
    text = (institution_name or "").strip()
    if not text:
        return []

    # 将 、（）() 替换为空格
    for ch in ("、", "（", "）", "(", ")"):
        text = text.replace(ch, " ")

    # 按空格拆分，去除首尾空白，保留长度 > 4 且不含噪声词的片段
    noise_terms = ("药物临床试验机构", "临床试验机构")
    parts = [p.strip() for p in text.split() if p.strip()]
    result = [p for p in parts if len(p) > 4 and p not in noise_terms]

    # 如果没有满足条件的片段，则使用原始 institution_name
    if not result:
        return [institution_name.strip()]
    return result
