"""中英混合伦理委员会名称清洗辅助函数.

提供中英混合伦理委员会名称的规则化清洗逻辑, 供 3_cn_eng_mixed_cleansing worker 调用.
"""

from __future__ import annotations

import re


def truncate_before_hospital(text: str) -> str:
    """若文本中包含“医院”，则按“医院”分隔取前半部分，并保留“医院”本身。

    规则:
    - 查找子串 "医院"
    - 若找到, 在该子串起始位置截断, 返回其前面的内容 + "医院", 并去除尾部空白
    - 若未找到, 则原样返回

    示例:
    - "中国人民解放军第八一医院医学伦理委员会（IEC）" -> "中国人民解放军第八一医院"
    - "北京协和医院伦理委员会" -> "北京协和医院"
    - "上海中山医院" -> "上海中山医院"
    - "伦理审查委员会（无医院名）" -> "伦理审查委员会（无医院名）"
    """
    if not text:
        return ""

    keyword = "医院"
    idx = text.find(keyword)
    if idx == -1:
        return text

    return (text[: idx + len(keyword)]).rstrip()


# 阿拉伯数字 → 中文数字单字符映射表
_DIGIT_TO_CN = {
    "0": "〇",
    "1": "一",
    "2": "二",
    "3": "三",
    "4": "四",
    "5": "五",
    "6": "六",
    "7": "七",
    "8": "八",
    "9": "九",
}


def normalize_multi_digit_to_chinese(text: str) -> str:
    """将文本中 2 个及以上连续阿拉伯数字逐位转换为中文数字，
    单独的 0 也转换为中文数字"〇"。

    规则:
    - 扫描文本中 ASCII 数字的连续段
    - 若连续段长度 >= 2, 逐位替换为中文数字
    - 若连续段长度 = 1 且为 "0", 替换为 "〇"
    - 其他单数字保持原样不处理

    示例:
     "中国人民解放军第307医院" -> "中国人民解放军第三〇七医院"
     "中国人民解放军第81医院"   -> "中国人民解放军第八一医院"
     "4 广东省人民医院"          -> "4 广东省人民医院"
     "0 号"                     -> "〇 号"
    """
    if not text:
        return ""

    chars = list(text)
    i = 0
    while i < len(chars):
        if not chars[i].isdigit():
            i += 1
            continue
        j = i
        while j < len(chars) and chars[j].isdigit():
            j += 1
        run_len = j - i
        if run_len >= 2 or chars[i] == "0":
            for k in range(i, j):
                chars[k] = _DIGIT_TO_CN.get(chars[k], chars[k])
        i = j
    return "".join(chars)


def pick_hospital_segment(text: str) -> str:
    """按空白拆分，选取包含"医院"的片段。

    规则:
    - 按任意空白字符拆分
    - 若存在包含"医院"的片段，返回该片段并去除首尾空白
    - 若无包含"医院"的片段，返回第一个片段；若为空则返回原文本

    示例:
     "北京协和医院 IEC"  -> "北京协和医院"
     "伦理审查委员会"     -> "伦理审查委员会"
    """
    if not text:
        return ""

    parts = text.split()
    if not parts:
        return text

    # 优先取包含"医院"的片段
    for part in parts:
        if "医院" in part:
            return part.strip()
    # 否则取第一个片段
    return parts[0].strip()


def pick_segment_by_unmatched_paren(text: str) -> str:
    """若文本包含"("但不包含")"，按"("拆分，选取包含"医院"的片段。

    规则:
    - 检查文本是否包含"("且不包含")"
    - 若不满足条件，原样返回
    - 若满足条件，按"("拆分
    - 遍历拆分片段，若包含"医院"则返回该片段
    - 否则返回第一个片段

    示例:
     "北京协和医院(分院"  -> "北京协和医院"
     "伦理委员会(分院"    -> "伦理委员会"
     "北京协和医院"       -> "北京协和医院"
     "北京协和医院(分院)" -> "北京协和医院(分院)"
    """
    if not text:
        return ""

    # 只有左括号无右括号时才处理
    if "(" not in text or ")" in text:
        return text

    parts = text.split("(")
    if not parts:
        return text

    # 优先取包含"医院"的片段
    for part in parts:
        if "医院" in part:
            return part.strip()
    # 否则取第一个片段
    return parts[0].strip()


def normalize_single_o_to_chinese(text: str) -> str:
    """若文本中所有 ASCII 字母均为 o（大小写均可），全部替换为"〇"。

    规则:
    - 提取文本中所有 [a-zA-Z]
    - 若所有字母均为 "o" 或 "O", 全部替换为 "〇"
    - 否则原样返回

    示例:
     "o"     -> "〇"
     "o 号"  -> "〇 号"
     "oo"    -> "〇〇"
     "Oo"    -> "〇〇"
     "no"    -> "no"
     "oa"    -> "oa"
    """
    if not text:
        return ""

    letters = re.findall(r"[a-zA-Z]", text)
    if letters and all(ch.lower() == "o" for ch in letters):
        return re.sub(r"[oO]", "〇", text)
    return text


def truncate_by_comma(text: str) -> str:
    """按逗号拆分，取前半部分。

    规则:
    - 查找第一个半角逗号 ","
    - 若找到, 在该位置截断, 返回其前面的内容, 并去除尾部空白
    - 若未找到, 则原样返回

    示例:
     "北京协和医院,东院" -> "北京协和医院"
     "北京协和医院"      -> "北京协和医院"
    """
    if not text:
        return ""

    idx = text.find(",")
    if idx == -1:
        return text

    return text[:idx].rstrip()


def strip_ethic_suffix(text: str) -> str:
    """将伦理委员会相关后缀替换为空格（按长度降序替换，避免部分匹配）。"""
    if not text:
        return ""

    # 按长度降序排列，长的先替换，避免部分匹配
    suffixes = [
        "生物医学研究伦理审查委员会",
        "药物临床试验伦理委员会",
        "医学伦理审查委员会",
        "独立伦理委员会",
        "伦理审查委员会",
        "伦理委员会",
        "临床试验",
    ]

    result = text
    for suffix in suffixes:
        result = result.replace(suffix, " ")
    return result


def truncate_after_last_digit(text: str) -> str:
    """若文本以数字开头，按最后一个数字截断并取其后内容。

    规则:
    - 检查首字符是否为 ASCII 数字
    - 若不是，原样返回
    - 若是，查找最后一个数字的位置，返回其后的内容

    示例:
     "123北京协和医院"   -> "北京协和医院"
     "12北京34协和医院"  -> "协和医院"
     "北京协和医院"      -> "北京协和医院"
    """
    if not text:
        return ""

    if not text[0].isdigit():
        return text

    last_idx = -1
    for i, ch in enumerate(text):
        if ch.isdigit():
            last_idx = i
    if last_idx == -1:
        return text

    return text[last_idx + 1 :].lstrip()


def truncate_before_last_alpha(text: str) -> str:
    """若文本以字母开头，按最后一个字母截断并取其前内容。

    规则:
    - 检查首字符是否为 ASCII 字母
    - 若不是，原样返回
    - 若是，查找最后一个字母的位置，返回其前的内容

    示例:
     "abc北京协和医院xyz" -> "abc北京协和医院xy"
     "abc北京协和医院"    -> "ab"
     "北京协和医院abc"    -> "北京协和医院abc"
    """
    if not text:
        return ""

    if not text[0].isalpha() or not text[0].isascii():
        return text

    last_idx = -1
    for i, ch in enumerate(text):
        if ch.isascii() and ch.isalpha():
            last_idx = i
    if last_idx == -1:
        return text

    return text[:last_idx].rstrip()


def truncate_trailing_paren_pair(text: str) -> str:
    """若文本以")"结尾且包含"("，取"("前面的内容。

    规则:
    - 检查文本是否以 ")" 结尾且包含 "("
    - 若满足，查找最后一个 "(" 的位置，返回其前的内容
    - 否则原样返回

    示例:
     "北京协和医院(分院)" -> "北京协和医院"
     "北京协和医院(分院"  -> "北京协和医院(分院"
     "北京协和医院"       -> "北京协和医院"
    """
    if not text:
        return ""

    if text.endswith(")") and "(" in text:
        idx = text.rfind("(")
        return text[:idx].rstrip()
    return text


def clean_cn_eng_mixed_name(text: str | None) -> str:
    """中英混合伦理委员会名称清洗统一入口.

    Args:
        text: 待清洗的原始名称（可能为 None 或空字符串）。

    Returns:
        清洗后的名称字符串；若输入为空则返回空字符串。
    """
    if not text:
        return ""

    # 按空格拆分，取包含"医院"的片段
    result: str = pick_hospital_segment(text.strip())
    # 截取"医院"之前的内容
    result = truncate_before_hospital(result)
    # 去除伦理委员会相关后缀
    result = strip_ethic_suffix(result)
    # 单独的 o → 〇
    result = normalize_single_o_to_chinese(result)
    # 2 位及以上连续数字 → 中文数字
    result = normalize_multi_digit_to_chinese(result)
    # 处理只有左括号无右括号的情况
    result = pick_segment_by_unmatched_paren(result)
    # 按逗号拆分，取前半部分
    result = truncate_by_comma(result)
    # 数字开头 → 取最后数字之后的字符
    result = truncate_after_last_digit(result)
    # 字母开头 → 取最后字母之前的字符
    result = truncate_before_last_alpha(result)
    # ")结尾且含(" → 取"("前面的内容
    result = truncate_trailing_paren_pair(result)

    return result.strip()
