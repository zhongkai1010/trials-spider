"""中英混合药品名称清洗辅助函数.

提供中英混合药品名称的规则化清洗逻辑，供 ``4_cn_eng_mixed_cleansing`` worker 调用。

基于 ``trials_drug_name`` 表 ``category=cn_eng_mixed`` 约 7.2 万条 ``clean_name``
样本归纳规则，目标是从 CDE/临床试验源字段中提取**可匹配的药品主体名称**（中文通用名、
研发代号或 INN），去掉商品名/英文名说明、剂型尾部、给药途径括号与重复拼接噪声。

扩展方式：
- 每条清洗规则实现为一个独立函数：``rule_xxx(text: str) -> str``
- 在 ``clean_cn_eng_mixed_name`` 及 ``_clean_*`` 路径函数中按固定顺序显式调用
- 规则函数应保证：空输入返回 ``""``，非空输入返回处理后的字符串（不抛异常）

剂型类后缀（注射液、片、胶囊等）保留在 clean_name 中，供分组与匹配使用；
本模块聚焦中英混排结构、元数据标签与英文制剂说明噪声。

对外仅暴露 ``clean_cn_eng_mixed_name``；``rule_*`` 为单步规则，供审查与单测。

数据形态概览（normalize 后）:
    - 约 70% 英文代号 + 中文剂型/规格，如 ``hlx37注射液`` → ``hlx37``
    - 约 28% 中英混排长描述，如 ``甲磺酸阿帕替尼片 英文名 apatinib … 商品名 艾坦``
      → ``甲磺酸阿帕替尼片``
    - 少量纯中文含数字/括号，如 ``吡格列酮片(i)`` → ``吡格列酮片``
"""

from __future__ import annotations

import re

from common.str_utils import collapse_whitespace

# CJK 汉字（与 classify_name 口径接近）
_HAS_CHINESE_RE = re.compile(r"[\u4e00-\u9fff\u3007]")
_HAS_ENGLISH_RE = re.compile(r"[a-zA-Z]")
_HAS_WHITESPACE_RE = re.compile(r"\s")
# 元数据标签：标签后多为冗余英文/商品名说明
_META_LABEL_RE = re.compile(
    r"\s+(?:英文名|商品名|研发代号|开发代号|原研名|暂定名|规格|剂型)\s+"
)
# 首部「通用名」字段标签
_LEADING_GENERIC_LABEL_RE = re.compile(r"^通用名\s+")
# 短英文代号内部空白（如 ``pf 08046047``、``ds 8201a``）
_SHORT_CODE_SPACE_RE = re.compile(
    r"^(?=[a-z0-9\s.\-/]{1,28}$)(?:[a-z0-9\s.\-/]*\d)[a-z0-9\s.\-/]*$",
    re.IGNORECASE,
)
# 首部中文注射标签后接拉丁药名
_CN_INJECTION_LATIN_LEAD_RE = re.compile(r"^(?:注射用|注射液)([a-z].*)$", re.IGNORECASE)
# 英文开头后紧跟中文剂型/说明（括号外）
_EN_LEADING_CJK_TAIL_RE = re.compile(
    r"^([a-z0-9][a-z0-9\s.\-/]*?)\s*[\u4e00-\u9fff]",
    re.IGNORECASE,
)
# 末尾罗马数字规格括号
_ROMAN_SPEC_PAREN_RE = re.compile(
    r"\s*[\(（](?:i{1,3}|iv|vi{0,2}|v)[\)）]\s*$",
    re.IGNORECASE,
)
# 末尾给药途径/形态括号（无实质药名信息）
_ROUTE_PAREN_RE = re.compile(
    r"\s*[\(（][^()（）]{0,40}(?:"
    r"皮下注射|静脉注射|肌内注射|皮内注射|鞘内注射|"
    r"雾化吸入|吸入给药|口服|注射|液态|浓溶液|"
    r"subcutaneous|intravenous|intramuscular|oral"
    r")[^()（）]{0,20}[\)）]\s*$",
    re.IGNORECASE,
)
# 英文制剂/剂型尾部说明（按长度降序在函数内迭代）
_EN_FORMULATION_SUFFIXES: tuple[str, ...] = (
    " powder for solution for injection",
    " powder for injection",
    " solution for injection",
    " pressurised metered dose inhalation solution",
    " for intravenous infusion",
    " for intravenous injection",
    " for subcutaneous injection",
    " for injection",
    " tablets",
    " tablet",
    " capsules",
    " capsule",
    " injection",
)
# 尾部中文规格噪声
_CN_TRAILING_SPEC_SUFFIXES: tuple[str, ...] = (
    "浓溶液组分",
    "浓溶液",
    "浓溶液浓度",
    "浓度溶液",
    "浓度",
)


def rule_strip_whitespace(text: str) -> str:
    """规则：去除首尾空白并折叠连续空白."""
    return collapse_whitespace(text)


def rule_strip_leading_generic_name_label(text: str) -> str:
    """规则：去掉首部「通用名」字段标签.

    Example:
        - ``"通用名 注射用a型肉毒毒素…"`` -> ``"注射用a型肉毒毒素…"``
    """
    if not text:
        return ""
    return _LEADING_GENERIC_LABEL_RE.sub("", text, count=1).strip()


def rule_take_prefix_before_metadata_labels(text: str) -> str:
    """规则：在「英文名/商品名/研发代号」等元数据标签前截断.

    Example:
        - ``"甲磺酸阿帕替尼片 英文名 apatinib tablets 商品名 艾坦"`` -> ``"甲磺酸阿帕替尼片"``
        - ``"布地奈德福莫特罗…160ug 4.5ug 英文名 budesonide… 商品名 信必可"``
          -> 截断至 ``英文名`` 之前
    """
    if not text:
        return ""
    match = _META_LABEL_RE.search(text)
    if match:
        return text[: match.start()].strip()
    return text


def rule_extract_latin_after_cn_injection_prefix(text: str) -> str:
    """规则：首部「注射用/注射液」后接拉丁药名时，保留拉丁部分.

    Example:
        - ``"注射液enfortumab vedotin"`` -> ``"enfortumab vedotin"``
        - ``"注射用gen1107"`` -> ``"gen1107"``
    """
    if not text:
        return ""
    match = _CN_INJECTION_LATIN_LEAD_RE.match(text)
    if match:
        return match.group(1).strip()
    return text


def rule_strip_english_leading_chinese_tail(text: str) -> str:
    """规则：英文代号后粘连中文剂型时，保留英文主体.

    Example:
        - ``"hlx37注射液"`` -> ``"hlx37"``
        - ``"bexicaserin口服液"`` -> ``"bexicaserin"``
        - ``"盐酸安罗替尼胶囊"`` -> 不变（中文开头）
    """
    if not text or _HAS_CHINESE_RE.search(text) is None:
        return text
    if not text or not ("a" <= text[0] <= "z"):
        return text
    match = _EN_LEADING_CJK_TAIL_RE.match(text)
    if not match:
        return text
    prefix = match.group(1).strip()
    return prefix if prefix else text


def rule_collapse_spaces_in_short_alnum_code(text: str) -> str:
    """规则：短英文代号内部的断裂空白合并（含数字的代号）.

    Example:
        - ``"pf 08046047"`` -> ``"pf08046047"``
        - ``"ds 8201a"`` -> ``"ds8201a"``
        - ``"recombinant human il 21"`` -> 不变（超长）
    """
    if not text or not _SHORT_CODE_SPACE_RE.fullmatch(text):
        return text
    return re.sub(r"\s+", "", text)


def rule_strip_trailing_english_formulation(text: str) -> str:
    """规则：去掉尾部英文制剂/剂型说明.

    Example:
        - ``"alk202 for injection"`` -> ``"alk202"``
        - ``"shr4640 tablet"`` -> ``"shr4640"``
        - ``"durvalumab(medi4736)"`` -> 不变
    """
    if not text:
        return ""
    result = text
    lower = result.lower()
    changed = True
    while changed:
        changed = False
        for suffix in _EN_FORMULATION_SUFFIXES:
            if lower.endswith(suffix):
                result = result[: -len(suffix)].rstrip(" ,;")
                lower = result.lower()
                changed = True
                break
    return result.strip()


def rule_strip_trailing_route_paren(text: str) -> str:
    """规则：去掉尾部给药途径/形态括号说明.

    Example:
        - ``"人胰岛素注射液(皮下注射)"`` -> ``"人胰岛素注射液"``
        - ``"吡格列酮片(i)"`` -> 由 ``rule_strip_roman_spec_paren`` 处理
    """
    if not text:
        return ""
    result = text
    while True:
        match = _ROUTE_PAREN_RE.search(result)
        if not match:
            break
        result = result[: match.start()].strip()
    return result


def rule_strip_roman_spec_paren(text: str) -> str:
    """规则：去掉尾部罗马数字规格括号 ``(i)`` / ``(ii)`` 等.

    Example:
        - ``"吡格列酮片(i)"`` -> ``"吡格列酮片"``
    """
    if not text:
        return ""
    result = text
    while True:
        match = _ROMAN_SPEC_PAREN_RE.search(result)
        if not match:
            break
        result = result[: match.start()].strip()
    return result


def rule_strip_trailing_cn_spec_noise(text: str) -> str:
    """规则：去掉尾部中文浓度/浓溶液等规格噪声.

    Example:
        - ``"重组抗cd20单克隆抗体注射液浓溶液"`` -> ``"重组抗cd20单克隆抗体注射液"``
    """
    if not text:
        return ""
    result = text
    changed = True
    while changed:
        changed = False
        for suffix in _CN_TRAILING_SPEC_SUFFIXES:
            if result.endswith(suffix):
                result = result[: -len(suffix)].strip()
                changed = True
                break
    return result


def rule_strip_leading_list_number(text: str) -> str:
    """规则：去掉首部列表编号 ``2 某某`` / ``3 …``.

    Example:
        - ``"2 盐酸二甲双胍片"`` -> ``"盐酸二甲双胍片"``
    """
    if not text:
        return ""
    return re.sub(r"^\d+\s+", "", text, count=1).strip()


def rule_strip_leading_open_paren(text: str) -> str:
    """规则：去掉首部孤立左括号（无闭合右括号时）.

    Example:
        - ``"(inactivated poliomyelitis vaccine …"`` -> ``"inactivated poliomyelitis vaccine …"``
    """
    if not text:
        return ""
    if text.startswith("("):
        return text[1:].strip()
    if text.startswith("（"):
        return text[1:].strip()
    return text


def rule_strip_orphan_opening_paren(text: str) -> str:
    """规则：仅有左括号无右括号时，按左括号截断.

    Example:
        - ``"某药(未完成说明"`` -> ``"某药"``
    """
    if not text:
        return ""
    if "(" in text and ")" not in text:
        return text.split("(", 1)[0].strip()
    if "（" in text and "）" not in text:
        return text.split("（", 1)[0].strip()
    return text


def rule_strip_glued_duplication(text: str) -> str:
    """规则：去掉首尾重复拼接的长英文描述.

    Example:
        - ``"influenza vaccine … adjuvantinfluenza vaccine …"`` -> 保留首段
        - ``"amlodipine … tabletsamlodipine …"`` -> 保留首段
    """
    if not text or len(text) < 40:
        return text

    half = len(text) // 2
    if text[:half] == text[half : half * 2]:
        return text[:half].strip()

    probe = min(24, len(text) // 3)
    if probe < 8:
        return text
    prefix = text[:probe]
    repeat_at = text.find(prefix, probe)
    if 0 < repeat_at < len(text) - probe:
        return text[:repeat_at].strip()
    return text


def rule_take_first_segment_when_multi_cjk_list(text: str) -> str:
    """规则：多个中文药名空格并列时取首段.

    Example:
        - ``"吡格列酮片 吡咯替尼片联合版"`` -> ``"吡格列酮片"``
        - ``"冻干粉 人血白蛋白"`` -> ``"冻干粉"``
    """
    if not text or _HAS_WHITESPACE_RE.search(text) is None:
        return text
    if _HAS_ENGLISH_RE.search(text) is not None:
        return text
    if _HAS_CHINESE_RE.search(text) is None:
        return text

    parts = [p for p in text.split(" ") if p]
    if len(parts) < 2:
        return text
    if not all(_HAS_CHINESE_RE.search(p) for p in parts):
        return text
    return parts[0].strip()


def rule_take_prefix_before_cjk_outside_parens(text: str) -> str:
    """规则：以拉丁字母开头且括号外出现汉字时，在首个汉字前截断.

    适用于 ``trastuzumab emtansine浓溶液`` 等英文 INN 后粘连中文规格；
    括号内中文（如 ``durvalumab(medi4736)``）不参与截断。

    Example:
        - ``"trastuzumab emtansine浓溶液"`` -> ``"trastuzumab emtansine"``
        - ``"durvalumab(medi4736)"`` -> 不变
    """
    if not text:
        return ""
    if _HAS_CHINESE_RE.search(text) is None or _HAS_ENGLISH_RE.search(text) is None:
        return text
    first_char = text[0]
    if not ("a" <= first_char <= "z"):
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


def _clean_english_lead(text: str) -> str:
    """英文开头的药品名：去制剂说明 + 代号规范化 + 去重复拼接."""
    result = rule_strip_glued_duplication(text)
    result = rule_strip_english_leading_chinese_tail(result)
    result = rule_take_prefix_before_cjk_outside_parens(result)
    result = rule_strip_trailing_english_formulation(result)
    result = rule_collapse_spaces_in_short_alnum_code(result)
    result = rule_strip_leading_open_paren(result)
    result = rule_strip_trailing_route_paren(result)
    result = rule_strip_roman_spec_paren(result)
    result = rule_strip_orphan_opening_paren(result)
    return result.strip()


def _clean_chinese_lead(text: str) -> str:
    """中文开头的混排名称：去元数据标签 + 规格/途径噪声."""
    result = rule_extract_latin_after_cn_injection_prefix(text)
    if result != text:
        return _clean_english_lead(result)

    result = rule_strip_leading_generic_name_label(text)
    result = rule_take_prefix_before_metadata_labels(result)
    result = rule_strip_leading_list_number(result)
    result = rule_strip_trailing_route_paren(result)
    result = rule_strip_roman_spec_paren(result)
    result = rule_strip_trailing_cn_spec_noise(result)
    result = rule_strip_orphan_opening_paren(result)
    return result.strip()


def _clean_mixed_both(text: str) -> str:
    """中英同时出现：按首字符分流后再做交叉规则."""
    stripped = text.lstrip()
    starts_with_latin = stripped and ("a" <= stripped[0] <= "z")

    if starts_with_latin:
        result = _clean_english_lead(text)
        return result.strip()

    result = _clean_chinese_lead(text)
    # 中文主体后可能仍带空格 + 英文说明（无「英文名」标签）
    if _HAS_ENGLISH_RE.search(result):
        result = rule_take_prefix_before_metadata_labels(result)
        # 空格后纯英文尾部（常见于 ``… 中文 beclometasone …``）
        match = re.search(r"^(.*[\u4e00-\u9fff])\s+[a-z].*$", result)
        if match:
            head = match.group(1).strip()
            if head:
                result = head
    return result.strip()


def _clean_cjk_with_noise(text: str) -> str:
    """仅含中文但含数字/括号/空格（无拉丁字母）."""
    result = rule_strip_leading_generic_name_label(text)
    result = rule_strip_leading_list_number(result)
    result = rule_take_first_segment_when_multi_cjk_list(result)
    result = rule_strip_trailing_route_paren(result)
    result = rule_strip_roman_spec_paren(result)
    result = rule_strip_trailing_cn_spec_noise(result)
    result = rule_strip_orphan_opening_paren(result)
    return result.strip()


def clean_cn_eng_mixed_name(text: str | None) -> str:
    """中英混合药品名称清洗统一入口.

    处理顺序:
        1. 去首尾空白
        2. 按字符组成路由到 ``_clean_mixed_both`` / ``_clean_english_lead`` /
           ``_clean_cjk_with_noise``
        3. 各路径内按固定顺序调用 ``rule_*``（详见对应 ``_clean_*`` 函数）

    Args:
        text: 待清洗的 clean_name（可能为 None 或仅空白）

    Returns:
        清洗后的名称；输入为空时返回空字符串

    Example:
        - ``"hlx37注射液"`` -> ``"hlx37"``
        - ``"pf 08046047"`` -> ``"pf08046047"``
        - ``"甲磺酸阿帕替尼片 英文名 apatinib tablets 商品名 艾坦"`` -> ``"甲磺酸阿帕替尼片"``
        - ``"alk202 for injection"`` -> ``"alk202"``
        - ``"吡格列酮片(i)"`` -> ``"吡格列酮片"``
        - ``None`` -> ``""``
    """
    if not text:
        return ""

    result = rule_strip_whitespace(text)
    if not result:
        return ""

    has_chinese = _HAS_CHINESE_RE.search(result) is not None
    has_english = _HAS_ENGLISH_RE.search(result) is not None

    if has_chinese and has_english:
        cleaned = _clean_mixed_both(result)
    elif has_english:
        cleaned = _clean_english_lead(result)
    elif has_chinese:
        cleaned = _clean_cjk_with_noise(result)
    else:
        return result

    return cleaned if cleaned else result
