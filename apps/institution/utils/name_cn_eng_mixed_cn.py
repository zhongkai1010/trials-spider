"""CN_ENG_MIXED 中文类清洗（含汉字路径）。

供 ``name_cn_eng_mixed.clean_cn_eng_mixed_name`` 路由调用。
"""

from __future__ import annotations

import re

_MULTI_ASCII_DIGITS_RE = re.compile(r"[0-9]{2,}")
# 易与「〇」混淆：拉丁 o (U+006F)、希腊 omicron ο (U+03BF)
_ZERO_LIKE_O = "oο"
_MULTI_O_RE = re.compile(r"[oο]{2,}")
_ISOLATED_O_RE = re.compile(rf"(?<![a-zA-Z{_ZERO_LIKE_O}])[oο](?![a-zA-Z{_ZERO_LIKE_O}])")
_ISOLATED_ASCII_DIGIT_RE = re.compile(r"(?<![0-9])([0-9])(?![0-9])")
_CDC_RE = re.compile(r"cdc", re.IGNORECASE)
_EM_DASH = "\u2014"
_TRAILING_PAREN_SUFFIX_RE = re.compile(r"\s*[\(（][^\(（\)）]*[\)）]\s*$")
_BRACKET_WRAPPED_RE = re.compile(r"^[\(（].*[\)）]$")

# 阿拉伯数字 → 中文数字单字符（0 使用「〇」）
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


def clean_cn_name(original: str, text: str) -> str:
    """中文类清洗入口（含汉字）。

    Args:
        original: 调用方传入的原始字符串。
        text: 去首尾空白后的工作副本。

    Returns:
        清洗结果。

    Example:
        - ``"北京 协和医院(东院) 备注"`` -> ``"协和医院"``
    """
    _ = original
    # 修复中文关键词被空格断开的情况（如“医 院”）。
    result = _normalize_broken_cn_keywords(text)
    # 优先去掉完整尾部括号说明，避免按空格选中括号内别名。
    result = _strip_trailing_paren_suffix(result)
    # 按空格取含医院/中心的片段
    result = _pick_cn_segment_by_space(result)
    # 截断第一个「医院」之后的内容
    result = _truncate_before_hospital(result)
    # 去掉末尾括号及括号内说明
    result = _strip_trailing_paren_suffix(result)
    # 仅有右括号无左括号时，按 ) 截断
    result = _strip_orphan_closing_paren(result)
    # 仅有左括号无右括号时，按 ( 截断
    result = _strip_orphan_opening_paren(result)
    # 全文仅有一个 em dash（—）时，替换为「一」
    result = _replace_lone_em_dash_with_yi(result)
    # 连续 2 位及以上阿拉伯数字逐位转中文数字
    result = _convert_multi_digits_to_chinese(result)
    # 连续 2 个及以上 o 转为「〇」（如第九 oo 医院）
    result = _convert_multi_o_to_zero(result)
    # 孤立 ASCII 数字（0-9）逐位转中文数字
    result = _convert_isolated_ascii_digit_to_chinese(result)
    # 孤立的 o / ο 转为「〇」
    result = _convert_isolated_o_to_zero(result)
    # 全文仅含 o 时全部转为「〇」
    result = _convert_only_o_text(result)
    # 拉丁字母仅有 c/d 时，将 cdc 替换为「疾病预防控制中心」
    result = _replace_cdc_with_full_name(result)
    # 字母开头时，去掉起始连续拉丁字母前缀
    result = _strip_after_leading_latin_letters(result)
    # 仅含拉丁字母 i 时，按 i 截断取前面
    result = _strip_before_lone_i(result)
    return result


def _replace_lone_em_dash_with_yi(text: str) -> str:
    """若文本中仅有一个 em dash（``—``，U+2014），将其替换为「一」。

    Example:
        - ``"蚌埠医学院第—附属医院"`` -> ``"蚌埠医学院第一附属医院"``
        - ``"川北医学院——南充市中心医院"`` -> ``"川北医学院——南充市中心医院"``（含 2 个，不变）
    """
    if text.count(_EM_DASH) != 1:
        return text
    return text.replace(_EM_DASH, "一")


def _replace_cdc_with_full_name(text: str) -> str:
    """若文本中的拉丁字母仅有 ``c`` / ``d``，将 ``cdc`` 替换为「疾病预防控制中心」。

    Example:
        - ``"永福县cdc"`` -> ``"永福县疾病预防控制中心"``
        - ``"北京CDC"`` -> ``"北京疾病预防控制中心"``
        - ``"hospital马偕纪念医院"`` -> ``"hospital马偕纪念医院"``（含其他字母，不变）
    """
    latin_letters = {ch.lower() for ch in re.findall(r"[a-zA-Z]", text)}
    if latin_letters != {"c", "d"}:
        return text
    return _CDC_RE.sub("疾病预防控制中心", text)


def _strip_after_leading_latin_letters(text: str) -> str:
    """若文本以拉丁字母开头，在起始连续拉丁字母段末尾截断，保留其后内容。

    Example:
        - ``"hospital马偕纪念医院"`` -> ``"马偕纪念医院"``
        - ``"l北京协和医院"`` -> ``"北京协和医院"``
        - ``"c医科大学总医院"`` -> ``"医科大学总医院"``
        - ``"北京协和医院"`` -> ``"北京协和医院"``（非字母开头，不变）
        - ``"hospital"`` -> ``"hospital"``（去掉前缀后为空，保留原文）
    """
    if not text or not text[0].isascii() or not text[0].isalpha():
        return text
    match = re.match(r"[a-zA-Z]+", text)
    if not match:
        return text
    remainder = text[match.end() :].strip()
    return remainder if remainder else text


def _strip_before_lone_i(text: str) -> str:
    """若文本中的拉丁字母仅有小写 ``i``，按第一个 ``i`` 拆分取前面部分。

    Example:
        - ``"中南大学湘雅三院i期临床研究室"`` -> ``"中南大学湘雅三院"``
        - ``"hospital马偕纪念医院"`` -> ``"hospital马偕纪念医院"``（含其他字母，不变）
    """
    if "i" not in text:
        return text
    latin_letters = set(re.findall(r"[a-zA-Z]", text))
    if latin_letters != {"i"}:
        return text
    return text.split("i", 1)[0].strip()


def _convert_only_o_text(text: str) -> str:
    """若文本仅由 ``o`` / 希腊 ``ο`` 组成，全部替换为「〇」。

    Example:
        - ``"o"`` -> ``"〇"``
        - ``"oo"`` -> ``"〇〇"``
        - ``"第三o七医院"`` -> ``"第三o七医院"``（含其他字符，不变）
    """
    if text and all(ch in _ZERO_LIKE_O for ch in text):
        return "〇" * len(text)
    return text


def _convert_multi_o_to_zero(text: str) -> str:
    """将连续 2 个及以上 ``o`` / ``ο`` 逐位转为「〇」。

    Example:
        - ``"第九oo医院"`` -> ``"第九〇〇医院"``
        - ``"第三o七医院"`` -> ``"第三o七医院"``（单个，由孤立规则处理）
    """

    def _replace(match: re.Match[str]) -> str:
        return "〇" * len(match.group(0))

    return _MULTI_O_RE.sub(_replace, text)


def _convert_isolated_ascii_digit_to_chinese(text: str) -> str:
    """将两侧均非数字的孤立 ASCII 数字逐位转为中文（0 → 〇）。

    Example:
        - ``"第7医学中心"`` -> ``"第七医学中心"``
        - ``"第9〇〇医院"`` -> ``"第九〇〇医院"``
        - ``"10医院"`` -> ``"10医院"``（2 位数字串由连续数字规则处理）
    """

    def _replace(match: re.Match[str]) -> str:
        return _DIGIT_TO_CN.get(match.group(1), match.group(1))

    return _ISOLATED_ASCII_DIGIT_RE.sub(_replace, text)


def _convert_isolated_o_to_zero(text: str) -> str:
    """将孤立的 ``o`` / ``ο`` 转为「〇」。

    Example:
        - ``"第三o二医院"`` -> ``"第三〇二医院"``
        - ``"第三ο二医院"`` -> ``"第三〇二医院"``（希腊 omicron）
    """
    return _ISOLATED_O_RE.sub("〇", text)


def _convert_multi_digits_to_chinese(text: str) -> str:
    """将连续 2 位及以上 ASCII 数字逐位转为中文数字（0 → 〇）。

    Example:
        - ``"中国人民解放军307医院"`` -> ``"中国人民解放军三〇七医院"``
        - ``"解放军81医院"`` -> ``"解放军八一医院"``
        - ``"4号"`` -> ``"4号"``（单 digit，不变）
    """

    def _replace(match: re.Match[str]) -> str:
        return "".join(_DIGIT_TO_CN.get(ch, ch) for ch in match.group(0))

    return _MULTI_ASCII_DIGITS_RE.sub(_replace, text)


def _strip_orphan_opening_paren(text: str) -> str:
    """若含 ``(`` / ``（`` 且不含对应右括号，按左括号截断取前面部分。

    Example:
        - ``"河北省精神卫生中心(河北省第六人民医院"`` -> ``"河北省精神卫生中心"``
        - ``"河北省精神卫生中心（河北省第六人民医院"`` -> ``"河北省精神卫生中心"``
        - ``"北京协和(分院)"`` -> ``"北京协和(分院)"``（含 ``)``，由其他规则处理）
    """
    if "(" in text and ")" not in text:
        return text.split("(", 1)[0].strip()
    if "（" in text and "）" not in text:
        return text.split("（", 1)[0].strip()
    return text


def _strip_orphan_closing_paren(text: str) -> str:
    """若以 ``)`` / ``）`` 结尾且不含对应左括号，按右括号拆分取前面部分。

    Example:
        - ``"山西省中医院)"`` -> ``"山西省中医院"``
        - ``"山西省中医院）"`` -> ``"山西省中医院"``
        - ``"北京协和(分院)"`` -> ``"北京协和(分院)"``（含 ``(``，不变）
    """
    if text.endswith(")") and "(" not in text:
        return text.split(")", 1)[0].strip()
    if text.endswith("）") and "（" not in text:
        return text.split("）", 1)[0].strip()
    return text


def _strip_trailing_paren_suffix(text: str) -> str:
    """若末尾是完整括号说明，去掉该括号说明。

    Example:
        - ``"北京协和(分院)"`` -> ``"北京协和"``
        - ``"青岛市海慈医疗集团 （青岛市中医医院）"`` -> ``"青岛市海慈医疗集团"``
        - ``"协和医院"`` -> ``"协和医院"``（无括号，不变）
    """
    return _TRAILING_PAREN_SUFFIX_RE.sub("", text).strip()


def _normalize_broken_cn_keywords(text: str) -> str:
    """修复中文机构关键词被空格断开的情况。

    Example:
        - ``"中国科学技术大学附属第一医 院"`` -> ``"中国科学技术大学附属第一医院"``
        - ``"广西壮族自治区癌症中 心"`` -> ``"广西壮族自治区癌症中心"``
    """
    result = text
    result = re.sub(r"医\s+院", "医院", result)
    result = re.sub(r"中\s+心", "中心", result)
    return result


def _truncate_before_hospital(text: str) -> str:
    """按「医院」拆分，保留第一个「医院」及其前面的字符。

    Example:
        - ``"贵州省人民医院东院"`` -> ``"贵州省人民医院"``
        - ``"急救中心"`` -> ``"急救中心"``（无「医院」，不变）
    """
    if "医院" not in text:
        return text
    head, _, _ = text.partition("医院")
    return f"{head}医院"


def _pick_cn_segment_by_space(text: str) -> str:
    """按空格拆分，优先取含「医院」或「中心」的非括号片段，否则取第一段非括号片段。

    Example:
        - ``"北京 协和医院 东院"`` -> ``"协和医院"``
        - ``"甘肃省医学科学研究院 (甘肃省肿瘤医院)"`` -> ``"甘肃省医学科学研究院"``
        - ``"某某 科技公司"`` -> ``"某某"``
    """
    parts = text.split()
    if not parts:
        return text

    plain_parts = [part for part in parts if not _BRACKET_WRAPPED_RE.fullmatch(part)]
    candidates = plain_parts or parts

    for part in candidates:
        if "医院" in part or "中心" in part:
            return part

    return candidates[0]
