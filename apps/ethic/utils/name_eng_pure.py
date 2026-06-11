"""纯英文伦理委员会名称清洗（eng_pure_cleansing worker 专用）。

基于 ``trials_ethic_committee_approval`` 表 ``category=eng_pure`` 约 97 条
``clean_name`` 样本归纳规则，目标是从英文伦理委员会全称中提取**机构或伦理组织主体名称**，
去掉 ethics committee / IRB / IEC 等后缀，以及乱序前缀（如
``institutional ethics committee sehgal nursing home``）。

对外仅暴露 ``clean_eng_pure_name``；其余 ``_`` 前缀函数为单步规则，供审查与单测。

清洗策略概览:
    1. 全半角/小写归一与常见拼写修正
    2. 去尾部括号说明
    3. 剥离乱序伦理前缀（``institutional ethics committee {org}``）
    4. 从尾部迭代剥离 ethics committee / IRB / IEC 等后缀
    5. 按内嵌伦理分隔符截断，再次尾部剥离
    6. 过滤 ``na`` / ``iec`` 等占位缩写

典型输入形态:
    - ``"sangini hospital ethics committee"`` -> ``"sangini hospital"``
    - ``"conscience independent ethics committee"`` -> ``"conscience"``
    - ``"institutional ethics committee sehgal nursing home"`` -> ``"sehgal nursing home"``
    - ``"optimum clinical research inc ethics review board"`` -> ``"optimum clinical research inc"``
    - ``"advarra irb"`` -> ``"advarra"``
    - ``"na"`` / ``"iec"`` -> ``""``
"""

from __future__ import annotations

import re

from common.str_utils import collapse_whitespace, fullwidth_to_halfwidth, to_lowercase

# 末尾完整括号说明（缩写、校区、编号等）
_TRAILING_PAREN_RE = re.compile(r"\s*[\(（][^\(（\)）]*[\)）]\s*$")

# 录入常见拼写错误，清洗前统一修正
_TYPO_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("commitiee", "committee"),
    ("ethiecs", "ethics"),
    ("idependent", "independent"),
    ("multispecialily", "multispeciality"),
)

# 无有效机构主体信息的占位/缩写
_INVALID_VALUES: frozenset[str] = frozenset(
    {
        "",
        "na",
        "n/a",
        "n a",
        "iec",
        "irb",
        "none",
        "null",
        "unknown",
        "tbd",
        "tba",
    }
)

# 伦理/IRB 后缀（按长度降序；由 _strip_suffixes_from_end 仅从尾部迭代剥离）
_ETHIC_SUFFIXES: tuple[str, ...] = (
    "institutional ethiecs committee",
    "institutional ethics committee",
    "independent ethics commitiee",
    "independent ethics committee",
    "biomedical research ethics committee",
    "biomedical research ethic committee",
    "institutional review board",
    "ethics review board",
    "ethics committee",
    "ethic committee",
    "review board",
    "independent ethics",
    " irb",
    " iec",
)

# 伦理短语在前、机构名在后的乱序前缀（由 _extract_after_ethic_prefix 剥离）
_ETHIC_PREFIXES: tuple[str, ...] = (
    "the ethics committee of ",
    "institutional ethics committee ",
    "human research ethics committee ",
)

# 嵌入机构名中间的伦理分隔符（由 _truncate_at_ethic_separator 取最早命中处截断）
_ETHIC_SEPARATORS: tuple[str, ...] = (
    " institutional ethics",
    " institutional review",
    " independent ethics",
    " ethics review board",
    " ethics committee",
    " ethics review",
    " irb",
    " iec",
)


def _normalize_base(text: str) -> str:
    """基础归一：全半角、小写、引号统一与空白折叠。

    示例:
        - ``"Sangini Hospital Ethics Committee"`` -> ``"sangini hospital ethics committee"``
        - ``"NEELIMA　HOSPITAL′S"`` -> ``"neelima hospital's"``（全角空格折叠）

    Args:
        text: 原始名称字符串。

    Returns:
        归一化后的单行小写文本。
    """
    s = fullwidth_to_halfwidth(text or "")
    s = to_lowercase(s)
    s = s.replace("′", "'").replace("’", "'")
    return collapse_whitespace(s)


def _fix_common_typos(text: str) -> str:
    """修正常见录入拼写错误。

    依据 ``_TYPO_REPLACEMENTS`` 做子串替换，便于后续后缀规则命中。

    示例:
        - ``"independent ethics commitiee"`` -> ``"independent ethics committee"``
        - ``"institutional ethiecs committee"`` -> ``"institutional ethics committee"``
        - ``"sangini hospital ethics committee"`` -> 不变

    Args:
        text: 已归一化的小写文本。

    Returns:
        拼写修正后的文本。
    """
    result = text
    for wrong, right in _TYPO_REPLACEMENTS:
        result = result.replace(wrong, right)
    return result


def _strip_suffixes_from_end(text: str, suffixes: tuple[str, ...]) -> str:
    """按长度降序，仅从尾部迭代剥离已知后缀。

    每次只剥离最长匹配的一项，循环直到无法再剥；支持 `` irb`` 等带前导空格的 token。

    示例:
        - ``"sangini hospital ethics committee"`` + ``_ETHIC_SUFFIXES``
          -> ``"sangini hospital"``
        - ``"advarra irb"`` -> ``"advarra"``
        - ``"optimum clinical research inc ethics review board"``
          -> ``"optimum clinical research inc"``

    Args:
        text: 待处理字符串。
        suffixes: 后缀列表（调用方应已按长度降序排列）。

    Returns:
        去掉尾部匹配后缀后的文本。
    """
    if not text:
        return ""

    result = text
    changed = True
    while changed:
        changed = False
        for suffix in suffixes:
            token = suffix if suffix.startswith(" ") else suffix
            if result.endswith(token):
                result = result[: -len(token)].rstrip(" ',")
                changed = True
                break
    return result


def _extract_after_ethic_prefix(text: str) -> str:
    """处理「institutional ethics committee {org}」等乱序前缀。

    伦理短语在前、机构名在后时，去掉前缀保留机构主体。

    示例:
        - ``"institutional ethics committee sehgal nursing home"`` -> ``"sehgal nursing home"``
        - ``"the ethics committee of saint francis university"`` -> ``"saint francis university"``
        - ``"sangini hospital ethics committee"`` -> 不变（非此前缀形态）

    Args:
        text: 待处理字符串。

    Returns:
        去掉 ``_ETHIC_PREFIXES`` 匹配前缀后的片段；无匹配时原样返回。
    """
    lower = text.lower()
    for prefix in _ETHIC_PREFIXES:
        if lower.startswith(prefix):
            return text[len(prefix) :].strip(" ',")
    return text


def _truncate_at_ethic_separator(text: str) -> str:
    """在嵌入的 ethics / IRB / IEC 分隔符处截断，保留机构主体。

    取最早出现的分隔符位置截断，避免 ``hospital ethics committee foo`` 类残留。

    示例:
        - ``"ibiome independent ethics committee"`` -> ``"ibiome"``
        - ``"conscience independent ethics committee"`` -> ``"conscience"``
        - ``"shanghai pulmonary hospital ethics committee"`` -> ``"shanghai pulmonary hospital"``
        - ``"good society for ethical research"`` -> 不变（``ethical`` 非 ``ethics`` 分隔符）

    Args:
        text: 待处理字符串。

    Returns:
        截断到首个伦理分隔符之前；无分隔符时原样返回。
    """
    lower = text.lower()
    cut_pos = -1
    for sep in _ETHIC_SEPARATORS:
        pos = lower.find(sep)
        if pos > 0 and (cut_pos < 0 or pos < cut_pos):
            cut_pos = pos
    if cut_pos > 0:
        return text[:cut_pos].strip(" ',")
    return text


def _strip_trailing_parentheses(text: str) -> str:
    """去除末尾括号说明。

    示例:
        - ``"jamia hamdard institutional ethics committee (jhiec)"``
          -> ``"jamia hamdard institutional ethics committee"``
        - ``"prudent independent ethics committee"`` -> 不变

    Args:
        text: 待处理字符串。

    Returns:
        去掉尾部 ``(...)`` / ``（…）`` 后的文本。
    """
    return _TRAILING_PAREN_RE.sub("", text or "").strip()


def _is_invalid(text: str) -> bool:
    """判断是否为占位或无主体信息的缩写。

    示例:
        - ``"na"`` -> ``True``
        - ``"iec"`` -> ``True``
        - ``"n/a"`` -> ``True``
        - ``"sangini hospital"`` -> ``False``

    Args:
        text: 清洗后的候选名称。

    Returns:
        属于 ``_INVALID_VALUES`` 时为 ``True``。
    """
    return collapse_whitespace(text).lower() in _INVALID_VALUES


def clean_eng_pure_name(text: str | None) -> str:
    """纯英文伦理委员会名称清洗统一入口。

    处理顺序:
        1. 归一化与常见拼写修正
        2. 去尾部括号说明
        3. 剥离乱序伦理前缀（``_extract_after_ethic_prefix``）
        4. 从尾部迭代剥离伦理/IRB 后缀（``_strip_suffixes_from_end``）
        5. 按内嵌分隔符截断（``_truncate_at_ethic_separator``）
        6. 再次尾部剥离并校验占位值（``_is_invalid``）

    示例:
        - ``"ibiome independent ethics committee"`` -> ``"ibiome"``
        - ``"shanghai pulmonary hospital ethics committee"`` -> ``"shanghai pulmonary hospital"``
        - ``"institutional ethics committee sehgal nursing home"`` -> ``"sehgal nursing home"``
        - ``"the ethics committee of s k yee school of health sciences saint francis university"``
          -> ``"s k yee school of health sciences saint francis university"``
        - ``"good society for ethical research"`` -> ``"good society for ethical research"``
          （``ethical`` 非 ethics 后缀，保留完整机构名）
        - ``"na"`` / ``"iec"`` / ``"n/a"`` -> ``""``

    Args:
        text: 待清洗的 ``clean_name``（可能为 None 或空字符串）。

    Returns:
        提取后的英文机构/伦理组织主体名称；占位缩写返回 ``""``。
    """
    if not text:
        return ""

    result = _fix_common_typos(_normalize_base(text.strip()))
    if not result or _is_invalid(result):
        return ""

    result = _strip_trailing_parentheses(result)
    result = _extract_after_ethic_prefix(result)
    result = _strip_suffixes_from_end(result, _ETHIC_SUFFIXES)
    result = _truncate_at_ethic_separator(result)
    result = _strip_suffixes_from_end(result, _ETHIC_SUFFIXES)
    result = collapse_whitespace(result).strip(" ',")

    if not result or _is_invalid(result):
        return ""
    return result
