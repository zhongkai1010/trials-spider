import re

from common.name_normalize import normalize_name


def _strip_clinical_trial_suffix(text: str) -> str:
    """去除文本末尾的临床试验机构相关后缀。

    匹配模式：``(国家)?(药物|医疗器械)?临床试验(管理)?机构$``

    Args:
        text: 已完成 normalize_name 的文本。

    Returns:
        去除后缀后的文本；无匹配时原样返回。
    """
    return re.sub(r"(国家)?(药物|医疗器械)?临床试验(管理)?机构$", "", text).strip()


def _truncate_before_first_space(text: str) -> str:
    """若文本包含空格，则取空格前的部分；否则返回原文本。

    Args:
        text: 需要截断的字符串（建议已完成 strip）。

    Returns:
        截断后的字符串；若未发现空格则原样返回。
    """
    if " " not in text:
        return text
    return text.split(" ", 1)[0]


def _truncate_before_first_paren(text: str) -> str:
    """若文本末尾包含括号附属信息，则去除括号及其内容，取主实体名称。

    仅当括号位于文本末尾时视为别名/科室/院区等附属信息并截断；
    若括号后有其他内容（如"树兰(杭州)医院"），则括号内为名称组成部分，保留。

    Args:
        text: 需要截断的字符串（建议已完成 strip）。

    Returns:
        截断后的字符串；若未发现 '(' 或括号不在末尾则原样返回。
    """
    idx = text.find("(")
    if idx < 0:
        return text
    end_idx = text.find(")", idx)
    if end_idx < 0:
        return text
    if end_idx < len(text) - 1:
        return text
    return text[:idx].strip()


def _replace_o_with_zero_if_lone_o(text: str) -> str:
    """若字符串中的 ASCII 字母全部是 'o'（不含其他字母），则将所有 'o' 替换为中文数字 '〇'。

    Args:
        text: 需要判断/替换的字符串（建议已完成 strip）。

    Returns:
        替换后的字符串；若不满足条件则返回原文本。
    """
    alpha_chars = [ch for ch in text if ch.isalpha() and ch.isascii()]
    if alpha_chars and all(ch in ("o", "O") for ch in alpha_chars):
        return text.replace("o", "\u3007").replace("O", "\u3007")
    return text


def _truncate_before_first_yaowu(text: str) -> str:
    """若文本包含"药物"，按"药物"分隔取前面文本。

    用于处理"临床试验机构"后缀剥离后残留的"药物"尾缀。

    Args:
        text: 需要判断/截断的字符串（建议已完成 strip）。

    Returns:
        截断后的字符串；若未发现"药物"则原样返回。
    """
    marker = "药物"
    if marker not in text:
        return text
    idx = text.find(marker)
    if idx < 0:
        return text
    return text[:idx]


def clean_name(text: str | None) -> str:
    """CFDI 场景的机构名清洗统一入口：提取单一主实体名称。

    处理流程：
    1. normalize_name 规范化（繁转简/全角转半角/分隔符转空格等）
    2. 剥离"临床试验机构"相关后缀（如"药物临床试验机构""医疗器械临床试验机构"）
    3. 去除末尾括号附属信息（仅括号在末尾时截断，中间位置保留）
    4. 按空格截断，取第一个空格前的名称（处理多名称并列场景）
    5. 特殊字符替换（o→〇）
    6. 按"药物"截断（处理残留尾缀）

    Args:
        text: 原始机构名称文本；为 None 时返回空字符串。

    Returns:
        清洗后的主实体名称。

    Examples:
        - ``"北京航天总医院临床试验机构"`` -> ``"北京航天总医院"``
        - ``"珠海市疾病预防控制中心医疗器械临床试验机构"`` -> ``"珠海市疾病预防控制中心"``
        - ``"邯郸市中心血站医疗器械临床试验机构"`` -> ``"邯郸市中心血站"``
        - ``"随州市中心医院(湖北医药学院附属随州医院)"`` -> ``"随州市中心医院"``
        - ``"树兰(杭州)医院"`` -> ``"树兰(杭州)医院"``
        - ``"山西省儿童医院 山西省妇幼保健院"`` -> ``"山西省儿童医院"``
    """
    result = normalize_name(text or "").strip()

    # region CFDI 文本结构处理
    # 1) 剥离"临床试验机构"相关后缀
    result = _strip_clinical_trial_suffix(result)

    # 2) 按 '(' 截断，取主实体（去除括号内的别名/附属信息）
    result = _truncate_before_first_paren(result)

    # 3) 按空格截断，取第一个名称（处理多名称并列场景）
    result = _truncate_before_first_space(result)

    # 4) 若 ASCII 字母仅由 'o' 组成：将所有 'o' 替换为中文数字 '〇'
    result = _replace_o_with_zero_if_lone_o(result)

    # 5) 若包含"药物"：截断取前半段（处理残留尾缀）
    result = _truncate_before_first_yaowu(result)
    # endregion

    return result.strip()
