"""中英混合申办方名称清洗辅助函数.

提供中英混合企业/机构名称的规则化清洗逻辑，供 ``4_cn_eng_mixed_cleansing`` worker 调用。

基于 ``trials_company_name`` 表 ``category=cn_eng_mixed`` 约 2.1 万条 ``clean_name``
样本归纳规则，目标是从申办方/生产企业全称中提取**单一主体公司名称**，去掉多机构连写、
角色前缀、编号列表与尾部英文说明。

扩展方式：
- 每条清洗规则实现为一个独立函数：``rule_xxx(text: str) -> str``
- 在 ``clean_cn_eng_mixed_name`` 及 ``_clean_*`` 路径函数中按固定顺序显式调用，并在调用处写清规则说明
- 规则函数应保证：空输入返回 ``""``，非空输入返回处理后的字符串（不抛异常）

对外仅暴露 ``clean_cn_eng_mixed_name``；``rule_*`` 为单步规则，供审查与单测。

数据形态概览（normalize 后）:
    - 约 93% 仅含中文与括号，如 ``卫材(中国)药业有限公司`` → 原样保留
    - 约 6% 英文主体，如 ``johnson johnson (china) investment ltd`` → 取首个法人实体
    - 少量中英混排或多机构连写，如 ``制剂生产企业 诺和诺德(中国)制药有限公司``
      → 取含「公司」的首个片段
"""

from __future__ import annotations

import re

from common.name_classify import is_cn_and_parens_only

# 是否含 CJK 汉字或表意数字「〇」（与 classify_name 口径一致）
_HAS_CHINESE_RE = re.compile(r"[\u4e00-\u9fff\u3007]")
# 是否含拉丁字母，用于中英文路径分流
_HAS_ENGLISH_RE = re.compile(r"[a-zA-Z]")
# 是否含空白字符，用于按空格选取机构片段
_HAS_WHITESPACE_RE = re.compile(r"\s")
# 是否含阿拉伯数字，用于编号列表与数字转中文规则
_HAS_DIGIT_RE = re.compile(r"\d")
# 首部编号列表：``1…2…`` 形态，取两数字之间的片段
_LEADING_NUMBERED_LIST_RE = re.compile(r"^\d+(.+?)\d")
# 英文法人后缀（词边界匹配；``llc`` 独立成词，避免误伤 ``wellcome``）
_LEGAL_SUFFIX_RE = re.compile(
    r"\b("
    r"unlimited company|"
    r"investment co\.?\s*ltd|investment ltd|"
    r"co\.?\s*ltd|co ltd|pte\.?\s*ltd|pte ltd|"
    r"s\.?\s*r\.?\s*l\.?|s r l|"
    r"gmbh|"
    r"llc|ltd|limited|inc|corporation|corp|plc|"
    r"ag|b\.?\s*v\.?|n\.?\s*v\.?"
    r")\b",
    re.IGNORECASE,
)
# 独立 ``llc`` 词，用于多实体英文连写时在第二家主体前截断
_LLC_WORD_RE = re.compile(r"\bllc\b", re.IGNORECASE)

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

# 多机构空格分段时跳过的角色/工序前缀（非公司主体名）
_CN_ROLE_PREFIXES: tuple[str, ...] = (
    "原液生产企业",
    "制剂生产企业",
    "连接子",
    "有效载荷",
)

# 中文公司主体截断锚点
_COMPANY_MARKER = "公司"


def rule_strip_whitespace(text: str) -> str:
    """规则：去除首尾空白.

    Args:
        text: 当前名称文本

    Returns:
        去除首尾空白后的文本

    Example:
        - ``"  卫材(中国)药业有限公司  "`` -> ``"卫材(中国)药业有限公司"``
    """
    return text.strip()


def rule_normalize_broken_cn_keywords(text: str) -> str:
    """规则：修复被空格断开的中文关键词（公司、制药、有限等）.

    CDE/CTR 源数据中常见 OCR 或录入导致的汉字间多余空格，合并后再走后续规则。

    Args:
        text: 当前名称文本

    Returns:
        合并断裂关键词后的文本；无汉字时原样返回

    Example:
        - ``"法 国 r p 谢 雷 制 药 厂"`` -> ``"法国r p谢雷制药厂"``（后续空格规则会拼接）
        - ``"默 沙 东 研 发 (中国) 有 限 公 司"`` -> ``"默沙东研发(中国)有限公司"``
        - ``"Pfizer Inc"`` -> 不变（无汉字）
    """
    if not text or _HAS_CHINESE_RE.search(text) is None:
        return text

    result = text
    for pattern, repl in (
        (r"有\s+限\s+公\s+司", "有限公司"),
        (r"股\s+份\s+有\s+限\s+公\s+司", "股份有限公司"),
        (r"制\s+药", "制药"),
        (r"生\s+物", "生物"),
        (r"科\s+技", "科技"),
        (r"公\s+司", "公司"),
    ):
        result = re.sub(pattern, repl, result)
    return result


def rule_take_prefix_before_cjk_outside_parens(text: str) -> str:
    """规则：中英混排且以拉丁字母开头时，在括号外首个汉字之前截断.

    括号内的中文说明（如生产职责描述）不参与截断点判定。

    Args:
        text: 当前名称文本

    Returns:
        截断后的文本；不满足条件时原样返回

    Example:
        - ``"Pfizer 北京协和医院"`` -> ``"Pfizer"``
        - ``"patheon inc (负责片剂生产及hdpe瓶包装)"`` -> 不变（汉字在括号内）
        - ``"北京协和医院 Beijing"`` -> 不变（首字符非字母）
    """
    if not text:
        return ""

    if _HAS_CHINESE_RE.search(text) is None or _HAS_ENGLISH_RE.search(text) is None:
        return text

    first_char = text[0]
    if not ("a" <= first_char <= "z" or "A" <= first_char <= "Z"):
        return text

    depth = 0
    for idx, ch in enumerate(text):
        if ch in "([（":
            depth += 1
        elif ch in ")]）":
            depth = max(0, depth - 1)
        elif depth == 0 and "\u4e00" <= ch <= "\u9fff":
            return text[:idx].rstrip()

    return text


def rule_strip_orphan_opening_paren(text: str) -> str:
    """规则：仅有左括号无右括号时，按左括号截断.

    常见于第二家机构名称或说明文字未闭合的情况。

    Args:
        text: 当前名称文本

    Returns:
        截断至首个未闭合左括号之前；无孤括号时原样返回

    Example:
        - ``"苏州盛迪亚生物医药有限公司(小分子 shr169106 …"`` -> ``"苏州盛迪亚生物医药有限公司"``
        - ``"patheon inc (负责片剂生产及hdpe"`` -> ``"patheon inc"``
        - ``"卫材(中国)药业有限公司"`` -> 不变（括号成对）
    """
    if not text:
        return ""
    if "(" in text and ")" not in text:
        return text.split("(", 1)[0].strip()
    if "（" in text and "）" not in text:
        return text.split("（", 1)[0].strip()
    return text


def rule_pick_space_segment_with_company(text: str) -> str:
    """规则：含汉字与空白时，跳过角色前缀，优先取含「公司」的首个完整片段.

    若 ``(地区)`` 与 ``有限公司`` 被空格拆开，会向前合并为完整公司名；
    若仅一个片段含「公司」且前面还有非角色前缀，则向前拼接（外国公司中文译名）；
    若均不含「公司」，将所有片段直接拼接（不加空格）。

    Args:
        text: 当前名称文本

    Returns:
        选取或拼接后的文本

    Example:
        - ``"制剂生产企业 诺和诺德(中国)制药有限公司"`` -> ``"诺和诺德(中国)制药有限公司"``
        - ``"欧康维视生物医药 (上海) 有限公司"`` -> ``"欧康维视生物医药(上海)有限公司"``
        - ``"丹麦爱尔开 阿贝优公司北京代表处"`` -> ``"丹麦爱尔开阿贝优公司北京代表处"``
        - ``"东莞宏远逸士生物技术药业有限公司 加拿大yes生物技术研究有限公司"``
          -> ``"东莞宏远逸士生物技术药业有限公司"``
        - ``"法 国 r p 谢 雷 制 药 厂"`` -> 拼接（无「公司」）
    """
    if not text:
        return ""

    if _HAS_CHINESE_RE.search(text) is None or _HAS_WHITESPACE_RE.search(text) is None:
        return text

    parts = text.split()
    if not parts:
        return text

    merged = _merge_spaced_company_parts(parts)
    suffix_only = {"有限公司", "股份有限公司", "有限责任公司"}
    company_indices = [
        idx
        for idx, part in enumerate(merged)
        if _COMPANY_MARKER in part and part not in suffix_only and part not in _CN_ROLE_PREFIXES
    ]
    if len(company_indices) == 1:
        idx = company_indices[0]
        prefix_parts = [part for part in merged[:idx] if part not in _CN_ROLE_PREFIXES]
        if prefix_parts:
            return "".join(prefix_parts + [merged[idx]])
        return merged[idx]

    for part in merged:
        if part in _CN_ROLE_PREFIXES:
            continue
        if _COMPANY_MARKER in part and part not in suffix_only:
            return part

    return "".join(parts)


def _merge_spaced_company_parts(parts: list[str]) -> list[str]:
    """合并被空格拆开的 ``(地区)``、法人后缀等片段.

    normalize 后常见 ``生物医药 (上海) 有限公司`` 被拆成三段，需合并后再选取公司主体。

    Args:
        parts: ``str.split()`` 得到的空白分段列表

    Returns:
        合并后的分段列表

    Example:
        - ``["欧康维视生物医药", "(上海)", "有限公司"]``
          -> ``["欧康维视生物医药(上海)有限公司"]``
    """
    suffix_only = {"有限公司", "股份有限公司", "有限责任公司"}
    merged: list[str] = []
    for part in parts:
        if not part:
            continue
        if part in suffix_only and merged:
            merged[-1] = merged[-1] + part
            continue
        if (part.startswith("(") or part.startswith("（") or part.endswith(")") or part.endswith("）")) and merged:
            merged[-1] = merged[-1] + part
            continue
        merged.append(part)
    return merged


def rule_take_first_segment_between_leading_digits(text: str) -> str:
    """规则：首部为数字编号列表时，取第一个数字与第二个数字之间的片段.

    多申办方/多生产企业枚举时，保留第一家主体。

    Args:
        text: 当前名称文本

    Returns:
        截取后的文本；非编号列表时原样返回

    Example:
        - ``"1中国科学技术大学2安徽医科大学3…"`` -> ``"中国科学技术大学"``
        - ``"1 msd ireland (carlow) 2 merck sharp dohme llc"`` -> ``"msd ireland (carlow)"``
        - ``"johnson johnson (china) investment ltd"`` -> 不变（非编号列表）
    """
    if not text:
        return ""

    if _HAS_DIGIT_RE.search(text) is None:
        return text

    match = _LEADING_NUMBERED_LIST_RE.match(text)
    if match is None:
        return text

    segment = match.group(1).strip()
    if not segment:
        return text
    return segment


def rule_take_through_first_legal_suffix(text: str) -> str:
    """规则：英文主体名取首个完整法人后缀之前（含后缀）.

    多机构连写时在第一个法人后缀处截断；``limited llc`` 等相邻后缀只保留前一个；
    单机构名称取最后一个法人后缀（如 ``tai tong ah co (pte) ltd`` 保留完整）。

    Args:
        text: 当前名称文本

    Returns:
        截取后的文本；无英文或无匹配后缀时原样返回

    Example:
        - ``"amgen manufacturing limited llc amgen technology …"`` -> ``"amgen manufacturing limited"``
        - ``"alexion pharma international operations limited alexion athlone …"``
          -> ``"alexion pharma international operations limited"``
        - ``"tai tong ah co (pte) ltd"`` -> 不变
        - ``"johnson johnson (china) investment ltd"`` -> 不变
    """
    if not text or _HAS_ENGLISH_RE.search(text) is None:
        return text

    matches = list(_LEGAL_SUFFIX_RE.finditer(text))
    if not matches:
        return text
    if len(matches) == 1:
        return text[: matches[0].end()].rstrip()

    first, second = matches[0], matches[1]
    between = text[first.end() : second.start()].strip()
    if len(between) <= 1:
        return text[: first.end()].rstrip()
    if len(between) >= 4:
        return text[: first.end()].rstrip()

    return text[: matches[-1].end()].rstrip()


def rule_take_prefix_before_second_legal_suffix(text: str) -> str:
    """规则：若同一文本含两个及以上法人后缀，截取至第一个后缀（含）.

    在 ``rule_take_through_first_legal_suffix`` 之后调用，兜底处理 ``limited llc`` 等连写形态。

    Args:
        text: 当前名称文本

    Returns:
        截取后的文本；少于两个后缀时原样返回

    Example:
        - ``"amgen manufacturing limited llc"`` -> ``"amgen manufacturing limited"``
        - ``"johnson johnson (china) investment ltd"`` -> 不变（仅一个后缀）
    """
    if not text or _HAS_ENGLISH_RE.search(text) is None:
        return text

    matches = list(_LEGAL_SUFFIX_RE.finditer(text))
    if len(matches) < 2:
        return text

    return text[: matches[0].end()].rstrip()


def rule_take_prefix_before_llc_word(text: str) -> str:
    """规则：含独立 ``llc`` 词时，取首个 ``llc`` 之前（词边界匹配）.

    与 ``rule_take_through_first_legal_suffix`` 互补：后者处理 ``limited`` 截断，
    本规则处理第二段 ``llc`` 实体。

    Args:
        text: 当前名称文本

    Returns:
        截取后的文本；无独立 ``llc`` 时原样返回

    Example:
        - ``"msd international gmbh (puerto rico branch) llc(singapore)"``
          -> ``"msd international gmbh (puerto rico branch)"``
        - ``"glaxo operations uk ltd (trading as glaxo wellcome operations)"`` -> 不变
    """
    if not text:
        return ""

    match = _LLC_WORD_RE.search(text)
    if match is None:
        return text

    result = text[: match.start()].rstrip()
    return result if result else text


def rule_convert_digits_to_upper_chinese_when_no_hao(text: str) -> str:
    """规则：含汉字与数字且全文不含「号」时，将阿拉伯数字逐位转为中文数字.

    0→〇，1→一，…，9→九。含「号」字（如门牌号）时不处理。

    Args:
        text: 当前名称文本

    Returns:
        转换后的文本

    Example:
        - ``"江苏707天然制药有限公司"`` -> ``"江苏七〇七天然制药有限公司"``
        - ``"海南省海口市秀英区南海大道283号"`` -> 不变（含「号」）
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
    return "".join(result_chars)


def rule_take_longest_segment_by_ideographic_period(text: str) -> str:
    """规则：含中文句号 ``。`` 时，按 ``。`` 拆段并取字符数最长的一段.

    两家中文公司名以句号连写时，通常较长段为完整主体名。

    Args:
        text: 当前名称文本

    Returns:
        最长片段；无 ``。`` 或有效段不足 2 段时原样返回

    Example:
        - ``"成都百利多特生物药业有限责任公司。四川百利药业有限责任公司"``
          -> ``"成都百利多特生物药业有限责任公司"``（等长时取最先出现的最长段）
        - ``"卫材(中国)药业有限公司"`` -> 不变（无 ``。``）
    """
    if not text:
        return ""
    if "。" not in text:
        return text

    parts = [part.strip() for part in text.split("。") if part.strip()]
    if len(parts) < 2:
        return text

    return max(parts, key=len)


def rule_take_prefix_through_first_company(text: str) -> str:
    """规则：文本含「公司」时，截取至第一个「公司」（含）为止.

    丢弃第一个「公司」之后的全部内容（常用于多家机构连写、括号说明等）。
    嵌入品牌名的拉丁字母（如 ``medpace``）在「公司」之前，不会被误截。

    Args:
        text: 当前名称文本

    Returns:
        截取后的文本；无「公司」时原样返回

    Example:
        - ``"苏州盛迪亚生物医药有限公司(小分子 江苏恒瑞医药股份有限公司"``
          -> ``"苏州盛迪亚生物医药有限公司"``
        - ``"北京medpace医药科技有限公司"`` -> ``"北京medpace医药科技有限公司"``
        - ``"Pfizer Inc"`` -> 不变（无「公司」）
    """
    if not text:
        return ""
    if _COMPANY_MARKER not in text:
        return text

    end_index = text.find(_COMPANY_MARKER) + len(_COMPANY_MARKER)
    return text[:end_index]


def rule_strip_trailing_noise_paren(text: str) -> str:
    """规则：去掉末尾单字母或明显噪声括号说明（保留 ``(china)``、``(carlow)`` 等地域信息）.

    Args:
        text: 当前名称文本

    Returns:
        去掉噪声括号后的文本

    Example:
        - ``"novartis farma s p a (i)"`` -> ``"novartis farma s p a"``
        - ``"medochemie ltd (central factory)"`` -> ``"medochemie ltd"``
        - ``"msd ireland (carlow)"`` -> 不变
        - ``"johnson johnson (china) investment ltd"`` -> 不变
    """
    if not text:
        return ""

    match = re.search(r"\s*[\(（]([^\(（\)）]+)[\)）]\s*$", text)
    if not match:
        return text

    content = match.group(1).strip().lower()
    if len(content) <= 2 and content.isalpha():
        return text[: match.start()].rstrip()
    noise_markers = ("trading as", "central factory", "factory", "trade as")
    if any(marker in content for marker in noise_markers):
        return text[: match.start()].rstrip()
    return text


def _clean_cn_paren_only(text: str) -> str:
    """仅含中文与括号的名称（约 93% 样本）.

    典型输入如 ``卫材(中国)药业有限公司``，绝大多数原样保留；
    仅对多机构连写、空格分段、孤括号等噪声做最小干预。

    Example:
        - ``"卫材(中国)药业有限公司"`` -> 不变
        - ``"成都恩沐生物科技有限公司 海正生物制药有限公司 …"`` -> ``"成都恩沐生物科技有限公司"``
    """
    # 修复断裂中文关键词
    result = rule_normalize_broken_cn_keywords(text)
    # 按空格选取含「公司」的片段
    result = rule_pick_space_segment_with_company(result)
    # 句号分隔时取最长段
    result = rule_take_longest_segment_by_ideographic_period(result)
    # 多机构连写时截取至第一个「公司」
    result = rule_take_prefix_through_first_company(result)
    # 未闭合括号说明截断
    result = rule_strip_orphan_opening_paren(result)
    return result


def _clean_en_company(text: str) -> str:
    """无汉字、含英文的公司名称.

    典型输入如 ``johnson johnson (china) investment ltd``；
    保留完整单机构法人名，截断多机构英文连写。

    Example:
        - ``"johnson johnson (china) investment ltd"`` -> 不变
        - ``"alexion pharma international operations limited alexion athlone …"``
          -> ``"alexion pharma international operations limited"``
    """
    # 编号列表取第一家
    result = rule_take_first_segment_between_leading_digits(text)
    # 多机构时在第一个法人后缀处截断
    result = rule_take_through_first_legal_suffix(result)
    # 兜底：limited llc 等相邻后缀
    result = rule_take_prefix_before_second_legal_suffix(result)
    # 第二段 llc 实体截断
    result = rule_take_prefix_before_llc_word(result)
    # 未闭合括号截断
    result = rule_strip_orphan_opening_paren(result)
    # 去掉末尾单字母/工厂说明等噪声括号
    result = rule_strip_trailing_noise_paren(result)
    return result.strip()


def _clean_mixed_company(text: str) -> str:
    """同时含汉字与拉丁字母的混排名称.

    按首字符分流：英文开头走英文法人规则；中文开头走「公司」锚点截断。

    Example:
        - ``"北京medpace医药科技有限公司"`` -> 不变
        - ``"patheon inc (负责片剂生产及hdpe瓶包装)"`` -> ``"patheon inc"``
        - ``"苏州盛迪亚生物医药有限公司(小分子 …"`` -> ``"苏州盛迪亚生物医药有限公司"``
    """
    stripped = text.lstrip()
    starts_with_latin = stripped and ("a" <= stripped[0] <= "z" or "A" <= stripped[0] <= "Z")

    if starts_with_latin:
        # 英文开头：括号外首个汉字前截断，再走英文法人规则
        result = rule_take_prefix_before_cjk_outside_parens(text)
        result = rule_take_first_segment_between_leading_digits(result)
        result = rule_take_through_first_legal_suffix(result)
        result = rule_take_prefix_before_second_legal_suffix(result)
        result = rule_take_prefix_before_llc_word(result)
        result = rule_strip_orphan_opening_paren(result)
        return result.strip()

    # 中文开头：截取至第一个「公司」，再处理空格分段与孤括号
    result = rule_take_prefix_through_first_company(text)
    result = rule_strip_orphan_opening_paren(result)
    result = rule_pick_space_segment_with_company(result)
    return result.strip()


def _clean_cn_with_noise(text: str) -> str:
    """仅含中文但含空格、数字等非纯中文成分.

    归类为 ``cn_eng_mixed`` 但无拉丁字母，如多机构空格连写、地址门牌等。

    Example:
        - ``"四川字库山制药有限公司 四川禾泰药业有限公司"`` -> ``"四川字库山制药有限公司"``
        - ``"江苏707天然制药有限公司"`` -> ``"江苏七〇七天然制药有限公司"``
    """
    result = rule_normalize_broken_cn_keywords(text)
    result = rule_pick_space_segment_with_company(result)
    result = rule_take_longest_segment_by_ideographic_period(result)
    result = rule_take_prefix_through_first_company(result)
    result = rule_convert_digits_to_upper_chinese_when_no_hao(result)
    result = rule_strip_orphan_opening_paren(result)
    return result


def clean_cn_eng_mixed_name(text: str | None) -> str:
    """中英混合申办方名称清洗统一入口.

    处理顺序:
        1. 去首尾空白
        2. 按字符组成路由到 ``_clean_cn_paren_only`` / ``_clean_en_company`` /
           ``_clean_mixed_company`` / ``_clean_cn_with_noise``
        3. 各路径内按固定顺序调用 ``rule_*``（详见对应 ``_clean_*`` 函数注释）

    Args:
        text: 待清洗的 clean_name（可能为 None 或仅空白）

    Returns:
        清洗后的名称；输入为空时返回空字符串

    Example:
        - ``"卫材(中国)药业有限公司"`` -> 不变
        - ``"johnson johnson (china) investment ltd"`` -> 不变
        - ``"制剂生产企业 诺和诺德(中国)制药有限公司"`` -> ``"诺和诺德(中国)制药有限公司"``
        - ``"苏州盛迪亚生物医药有限公司(小分子 … 江苏恒瑞医药股份有限公司)"``
          -> ``"苏州盛迪亚生物医药有限公司"``
        - ``"北京medpace医药科技有限公司"`` -> 不变（英文嵌入品牌名，保留至「公司」）
        - ``"amgen manufacturing limited llc amgen technology …"`` -> ``"amgen manufacturing limited"``
        - ``None`` -> ``""``
    """
    if not text:
        return ""

    # region 1. 初始化
    result = rule_strip_whitespace(text)
    if not result:
        return ""
    # endregion

    # region 2. 按字符组成路由到对应清洗路径
    if is_cn_and_parens_only(result):
        return _clean_cn_paren_only(result)

    has_chinese = _HAS_CHINESE_RE.search(result) is not None
    has_english = _HAS_ENGLISH_RE.search(result) is not None

    if has_chinese and has_english:
        return _clean_mixed_company(result)
    if has_english:
        return _clean_en_company(result)
    if has_chinese:
        return _clean_cn_with_noise(result)
    # endregion

    return result
