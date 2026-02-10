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


def pick_primary_entity(text: str) -> str:
    """从已规范化的文本中提取"第一个机构实体"，再做括号后缀处理。

    规则：
    1) 从字符串中提取"第一个机构实体"：
       - 遇到括号 '(' ... ')' 时，括号内的空格不作为分隔符
       - 在括号外遇到第一个空格/制表符等空白字符时截断（用于处理"多个机构名称拼接"的情况）
    2) 对提取出的第一个实体，若其以 ')' 结尾且包含 '('，认为括号是"后缀别名"，取 '(' 之前部分作为主名。

    示例：
    - 随州市中心医院(湖北医药学院附属随州医院) -> 随州市中心医院
    - 山东省第二人民医院(山东省耳鼻喉医院 山东省耳鼻喉研究所) -> 山东省第二人民医院
    - 阳泉煤业(集团)有限责任公司总医院 -> 保持不变（括号在中间）
    """
    s = (text or "").strip()
    if not s:
        return ""

    # 将小写字母 o 替换为中文数字〇（处理 OCR 等场景的误识别）
    s = s.replace("o", "\u3007")

    # 先提取第一个实体：在括号外遇到空白即截断
    depth = 0
    first = []
    for ch in s:
        if ch in ("(", "\uff08"):
            depth += 1
            first.append(ch)
            continue
        if ch in (")", "\uff09"):
            if depth > 0:
                depth -= 1
            first.append(ch)
            continue
        if depth == 0 and ch.isspace():
            break
        first.append(ch)

    picked = "".join(first).strip()
    if not picked:
        return ""

    # 再做括号后缀截断（仅当括号在末尾）
    if picked.endswith((")", "\uff09")) and ("(" in picked or "\uff08" in picked):
        # 找到与"末尾右括号"匹配的左括号位置（支持嵌套括号）
        bal = 0
        open_idx = -1
        for i in range(len(picked) - 1, -1, -1):
            ch = picked[i]
            if ch in (")", "\uff09"):
                bal += 1
            elif ch in ("(", "\uff08"):
                if bal > 0:
                    bal -= 1
                    if bal == 0:
                        open_idx = i
                        break
        if open_idx > 0:
            before = picked[:open_idx].strip()
            return before or picked

    return picked
