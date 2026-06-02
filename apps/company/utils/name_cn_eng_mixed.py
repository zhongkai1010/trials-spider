"""中英混合申办方名称清洗辅助函数.

提供中英混合企业/机构名称的规则化清洗逻辑，供 ``4_cn_eng_mixed_cleansing`` worker 调用。

扩展方式：
- 每条清洗规则实现为一个独立函数：``rule_xxx(text: str) -> str``
- 在 ``clean_cn_eng_mixed_name`` 中按固定顺序显式调用，并在调用处写清规则说明
- 规则函数应保证：空输入返回 ``""``，非空输入返回处理后的字符串（不抛异常）
"""

from __future__ import annotations

import re

_HAS_CHINESE_RE = re.compile(r"[\u4e00-\u9fff]")
_HAS_ENGLISH_RE = re.compile(r"[a-zA-Z]")
_HAS_WHITESPACE_RE = re.compile(r"\s")
_HAS_DIGIT_RE = re.compile(r"\d")
_FIRST_LATIN_LETTER_RE = re.compile(r"[a-zA-Z]")
_FIRST_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
_LEADING_NUMBERED_LIST_RE = re.compile(r"^\d+(.+?)\d")

# 阿拉伯数字 → 中文数字单字符（0 使用「〇」，与项目其它模块一致）
_DIGIT_TO_CN: dict[str, str] = {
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


def rule_strip_whitespace(text: str) -> str:
    """规则：去除首尾空白.

    Args:
        text: 当前名称文本

    Returns:
        去除首尾空白后的文本
    """
    return text.strip()


def _first_latin_letter_index(text: str) -> int | None:
    """返回文本中首个拉丁字母的下标；无字母时返回 None。"""
    match = _FIRST_LATIN_LETTER_RE.search(text)
    if match is None:
        return None
    return match.start()


def _first_cjk_char_index(text: str) -> int | None:
    """返回文本中首个 CJK 统一汉字的下标；无汉字时返回 None。"""
    match = _FIRST_CJK_CHAR_RE.search(text)
    if match is None:
        return None
    return match.start()


def rule_take_prefix_through_last_chinese_when_mixed(text: str) -> str:
    """规则：中英混排且以中文开头时，取首个拉丁字母之前的片段。

    仅当文本同时含 CJK 汉字与拉丁字母，且首字符为汉字时生效：
    在**第一个英文字母**出现之前截断（保留该位置前的中文及符号），
    丢弃其后英文段及再出现的中文（如 ``ab公司(瑞典`` 等）。

    纯中文、纯英文、以英文/数字/符号开头等情形不处理。

    Args:
        text: 当前名称文本

    Returns:
        截断并去除尾部空白后的文本；不满足条件时原样返回

    Example:
        - ``"奥克特珐玛ab公司(瑞典"`` -> ``"奥克特珐玛"``
        - ``"北京协和医院 Beijing"`` -> ``"北京协和医院"``
        - ``"赛诺菲winthrop公司"`` -> ``"赛诺菲"``
        - ``"Pfizer 北京"`` -> ``"Pfizer 北京"``（首字符非中文，不变）
    """
    if not text:
        return ""

    if _HAS_CHINESE_RE.search(text) is None or _HAS_ENGLISH_RE.search(text) is None:
        return text

    first_char = text[0]
    if not ("\u4e00" <= first_char <= "\u9fff"):
        return text

    first_latin_index = _first_latin_letter_index(text)
    if first_latin_index is None:
        return text

    result = text[:first_latin_index].rstrip()
    return result


def rule_take_prefix_through_last_letter_when_mixed(text: str) -> str:
    """规则：中英混排且以拉丁字母开头时，取首个汉字之前的片段。

    仅当文本同时含 CJK 汉字与拉丁字母，且首字符为拉丁字母时生效：
    在**第一个汉字**出现之前截断（保留英文段及其后的括号、空格等符号），
    丢弃其后中文段及再出现的英文。

    纯中文、纯英文、以汉字/数字/符号开头等情形不处理。

    Args:
        text: 当前名称文本

    Returns:
        截断后的文本；不满足条件时原样返回

    Example:
        - ``"ferring gmbh(粉剂) wulfing pharma gmbh"`` -> ``"ferring gmbh("``
        - ``"Pfizer 北京协和医院"`` -> ``"Pfizer "``
        - ``"patheon inc (负责片剂生产及hdpe"`` -> ``"patheon inc ("``
        - ``"北京协和医院 Beijing"`` -> ``"北京协和医院 Beijing"``（首字符非字母，不变）
    """
    if not text:
        return ""

    if _HAS_CHINESE_RE.search(text) is None or _HAS_ENGLISH_RE.search(text) is None:
        return text

    first_char = text[0]
    if not ("a" <= first_char <= "z" or "A" <= first_char <= "Z"):
        return text

    first_cjk_index = _first_cjk_char_index(text)
    if first_cjk_index is None:
        return text

    result = text[:first_cjk_index]
    return result


def rule_pick_space_segment_with_company_or_join(text: str) -> str:
    """规则：含汉字与空白时，按空格拆段，优先取含「公司」的片段，否则全部拼接。

    仅当文本同时含 CJK 汉字与空白字符时生效：

    1. 按空白拆成片段（连续空白视为一个分隔符）
    2. 按顺序遍历，若某片段含「公司」则返回该片段（取首个匹配）
    3. 若均不含「公司」，将所有片段直接拼接（不加空格）

    无汉字、无空白时原样返回。

    Args:
        text: 当前名称文本

    Returns:
        选取或拼接后的文本

    Example:
        - ``"东莞宏远逸士生物技术药业有限公司 加拿大yes生物技术研究有限公司"``
          -> ``"东莞宏远逸士生物技术药业有限公司"``
        - ``"法 国 r p 谢 雷 制 药 厂"`` -> ``"法国r p谢雷制药厂"``（无「公司」，拼接）
        - ``"北京协和医院"`` -> ``"北京协和医院"``（无空白，不变）
    """
    if not text:
        return ""

    if _HAS_CHINESE_RE.search(text) is None:
        return text
    if _HAS_WHITESPACE_RE.search(text) is None:
        return text

    parts = text.split()
    if not parts:
        return text

    for part in parts:
        if "公司" in part:
            return part

    result = "".join(parts)
    return result


def rule_take_first_segment_between_leading_digits(text: str) -> str:
    """规则：首部为数字编号列表时，取第一个数字与第二个数字之间的片段。

    仅当文本同时含 CJK 汉字与阿拉伯数字，且以数字开头、并在其后再次出现数字时生效：
    形如 ``1中国科学技术大学2安徽医科大学3…``，取 ``1`` 与 ``2`` 之间的
    ``中国科学技术大学``（首个被数字夹住的片段）。

    不以数字开头、仅有一段数字、或夹住片段中无汉字时原样返回。

    Args:
        text: 当前名称文本

    Returns:
        截取后的文本

    Example:
        - ``"1中国科学技术大学2安徽医科大学3安徽省计划生育科学技术研究所"``
          -> ``"中国科学技术大学"``
        - ``"中国科学技术大学"`` -> ``"中国科学技术大学"``（非编号列表，不变）
    """
    if not text:
        return ""

    if _HAS_CHINESE_RE.search(text) is None or _HAS_DIGIT_RE.search(text) is None:
        return text

    match = _LEADING_NUMBERED_LIST_RE.match(text)
    if match is None:
        return text

    segment = match.group(1)
    if _HAS_CHINESE_RE.search(segment) is None:
        return text

    return segment


def rule_convert_digits_to_upper_chinese_when_no_hao(text: str) -> str:
    """规则：含汉字与数字且全文不含「号」时，将阿拉伯数字逐位转为中文数字。

    0→〇，1→一，…，9→九。文本中含「号」字（如「门牌号」「第5号」）时不处理。

    Args:
        text: 当前名称文本

    Returns:
        转换后的文本

    Example:
        - ``"4 广东省人民医院"`` -> ``"四 广东省人民医院"``
        - ``"江苏707天然制药有限公司"`` -> ``"江苏七〇七天然制药有限公司"``
        - ``"门牌号12"`` -> 不变（含「号」）
    """
    if not text:
        return ""

    if _HAS_CHINESE_RE.search(text) is None or _HAS_DIGIT_RE.search(text) is None:
        return text
    if "号" in text:
        return text

    result_chars: list[str] = []
    for ch in text:
        if ch.isdigit():
            result_chars.append(_DIGIT_TO_CN.get(ch, ch))
        else:
            result_chars.append(ch)
    result = "".join(result_chars)
    return result


def rule_take_longest_segment_by_ideographic_period(text: str) -> str:
    """规则：含中文句号 ``。`` 时，按 ``。`` 拆段并取字符数最长的一段。

    按 ``。`` 拆分后去除各段首尾空白，忽略空段；若有效段不足 2 段则原样返回。
    多段等长时取最先出现的最长段。

    Args:
        text: 当前名称文本

    Returns:
        最长片段；不满足条件时原样返回

    Example:
        - ``"短名。北京协和医院药物临床试验机构"`` -> ``"北京协和医院药物临床试验机构"``
        - ``"成都迈科康生物科技有限公司。上海迈科康生物科技有限公司"``
          -> ``"成都迈科康生物科技有限公司"``（等长时取第一段）
        - ``"北京协和医院"`` -> 不变（无 ``。``）
    """
    if not text:
        return ""
    if "。" not in text:
        return text

    parts = [part.strip() for part in text.split("。") if part.strip()]
    if len(parts) < 2:
        return text

    result = max(parts, key=len)
    return result


_COMPANY_MARKER = "公司"


def rule_take_prefix_through_first_company(text: str) -> str:
    """规则：文本含「公司」时，截取至第一个「公司」（含）为止。

    丢弃第一个「公司」之后的全部内容（常用于多家机构连写、括号说明等）。

    Args:
        text: 当前名称文本

    Returns:
        截取后的文本；无「公司」时原样返回

    Example:
        - ``"苏州盛迪亚生物医药有限公司(小分子 江苏恒瑞医药股份有限公司"``
          -> ``"苏州盛迪亚生物医药有限公司"``
        - ``"北京某某公司全资子公司"`` -> ``"北京某某公司"``
        - ``"Pfizer Inc"`` -> 不变（无「公司」）
    """
    if not text:
        return ""
    if _COMPANY_MARKER not in text:
        return text

    end_index = text.find(_COMPANY_MARKER) + len(_COMPANY_MARKER)
    result = text[:end_index]
    return result


_LLC_MARKER = "llc"


def rule_take_prefix_before_llc(text: str) -> str:
    """规则：文本含 ``llc``（不区分大小写）时，取首个 ``llc`` 之前的片段。

    不含 ``llc`` 时原样返回；截取后去除尾部空白。

    Args:
        text: 当前名称文本

    Returns:
        截取后的文本

    Example:
        - ``"msd international gmbh (puerto rico branch) llc(singapore)"``
          -> ``"msd international gmbh (puerto rico branch)"``
        - ``"MSD International GmbH LLC"`` -> ``"MSD International GmbH"``
        - ``"Pfizer Inc"`` -> 不变（无 ``llc``）
    """
    if not text:
        return ""

    lower_text = text.lower()
    llc_index = lower_text.find(_LLC_MARKER)
    if llc_index < 0:
        return text

    result = text[:llc_index].rstrip()
    return result


def clean_cn_eng_mixed_name(text: str | None) -> str:
    """中英混合申办方名称清洗统一入口.

    按下方注释顺序依次应用各条 ``rule_*`` 函数；顺序会影响最终结果。
    某条规则无匹配时，对应函数应原样返回入参文本。

    Args:
        text: 待清洗的 clean_name（可能为 None 或仅空白）

    Returns:
        清洗后的名称；输入为空时返回空字符串
    """
    if not text:
        return ""

    # region 1. 初始化
    result = text.strip()
    # endregion

    # region 2. 按序执行清洗规则（新增规则时在此追加调用与注释）
    # 规则 1：去除首尾空白
    result = rule_strip_whitespace(result)

    # 规则 2：中英混排且以中文开头 → 取首个英文字母之前
    result = rule_take_prefix_through_last_chinese_when_mixed(result)

    # 规则 3：中英混排且以字母开头 → 取首个汉字之前
    result = rule_take_prefix_through_last_letter_when_mixed(result)

    # 规则 4：含中文与空格 → 按空格拆段，有「公司」取该段，否则全部拼接
    result = rule_pick_space_segment_with_company_or_join(result)

    # 规则 5：数字编号列表（1…2…）→ 取第一个数字与第二个数字之间的片段
    result = rule_take_first_segment_between_leading_digits(result)

    # 规则 6：含中文与数字且不含「号」→ 阿拉伯数字逐位转中文数字（一、二…）
    result = rule_convert_digits_to_upper_chinese_when_no_hao(result)

    # 规则 7：含 ``。`` → 按句号拆段，取字符数最长的一段
    result = rule_take_longest_segment_by_ideographic_period(result)

    # 规则 8：含「公司」→ 截取至第一个「公司」（含）
    result = rule_take_prefix_through_first_company(result)

    # 规则 9：含 llc（不区分大小写）→ 取首个 llc 之前
    result = rule_take_prefix_before_llc(result)
    # endregion

    return result
