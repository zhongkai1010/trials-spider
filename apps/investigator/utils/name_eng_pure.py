"""纯英文研究者名称清洗（eng_pure_cleansing worker 专用）。

对外仅暴露 ``clean_eng_pure_name``：从已规范化的 ``clean_name`` 中抽取英文研究者姓名。

数据特征（``trials_investigator_name.category = eng_pure``，约 23 万条）：
- 绝大多数为 ``[a-z ]`` 的人名，含西方名姓、东亚拼音、中间名缩写等。
- 高频噪声：占位（``na`` / ``n a`` / ``dr anon``）、申办方占位（``novartis pharmaceuticals``）、
  角色词（``investigator``）、头衔（``dr`` / ``prof`` / ``md`` 等）。
- 少量误分类的机构名（``sheba medical center`` 等），按机构短语整段剔除。

清洗策略概览：
- 去括号说明、数字、英文头衔与角色/申办方噪声词。
- 机构专用短语命中时返回空串，便于 worker 重算 ``category`` 为 ``none_lang``。
- 不做姓名顺序归一（``schenker michael`` 与 ``michael schenker`` 保持原样）。
"""

from __future__ import annotations

import re

from common.str_utils import collapse_whitespace, fullwidth_to_halfwidth, to_lowercase

_BRACKET_CONTENT_RE = re.compile(r"[\(\[][^\)\]]*[\)\]]")
_ASCII_DIGITS_RE = re.compile(r"\d+")
_PUNCT_TO_SPACE_RE = re.compile(r"[,;:/\\|，；：、。？！?！.&]+")
# 整段为机构名（非研究者姓名）时的匹配
_INSTITUTION_ONLY_RE = re.compile(
    r"^(?:[a-z]+(?:\s+[a-z]+){0,8}\s+)?(?:"
    r"medical\s+center|medical\s+centre|"
    r"health\s+sciences(?:\s+center|\s+centre)?|"
    r"university(?:\s+of\s+[a-z]+(?:\s+[a-z]+){0,10})?|"
    r"(?:general|memorial|national)\s+hospital|"
    r"hospital|"
    r"research\s+inst(?:itute)?|"
    r"clinical\s+research|"
    r"health\s+sciences"
    r")\s*$",
)
# 英文头衔 / 学位缩写（按单词剔除，保留姓名与中间名缩写）
_TITLE_WORDS = frozenset(
    {
        "assoc",
        "chair",
        "dr",
        "fam",
        "md",
        "mbbs",
        "mbchb",
        "med",
        "mmed",
        "mrcpch",
        "mr",
        "mrs",
        "ms",
        "ph",
        "phd",
        "prof",
        "professor",
    },
)
# 角色、申办方、机构噪声词（按单词剔除）
_ROLE_NOISE_WORDS = frozenset(
    {
        "anon",
        "anonymous",
        "clinical",
        "inst",
        "institute",
        "investigator",
        "novartis",
        "pharma",
        "pharmaceutical",
        "pharmaceuticals",
        "pharmceuticals",
        "pin",
        "research",
        "smo",
    },
)
# 机构尾部短语（长优先）；剥离后若仅剩机构词则视为无效姓名
_INSTITUTION_TAIL_PHRASES = (
    "university medical center",
    "health sciences center",
    "health sciences centre",
    "medical center",
    "medical centre",
    "research institute",
    "research inst",
    "clinical research",
    "health sciences",
    "cancer center",
    "cancer centre",
    "general hospital",
    "memorial hospital",
)
# 机构尾部短语剥离后，前缀中残留的纯机构单词（非人名成分）
_TRAILING_INSTITUTION_WORDS = frozenset(
    {
        "center",
        "centre",
        "clinical",
        "health",
        "hospital",
        "inst",
        "institute",
        "medical",
        "research",
        "sciences",
        "university",
    },
)
# 清洗结果视为无有效研究者姓名
_PLACEHOLDER_VALUES = frozenset(
    {
        "",
        "anon",
        "anonymous",
        "investigator",
        "n a",
        "n/a",
        "na",
        "none",
        "null",
        "tbd",
        "tba",
        "unknown",
    },
)


def _normalize_base(text: str) -> str:
    """基础归一：全半角、大小写、括号形态、标点与空白。

    示例:
        - ``"Dr. John Smith"`` -> ``"dr john smith"``
        - ``"Mary,Jane"`` -> ``"mary jane"``

    Args:
        text: 原始名称字符串。

    Returns:
        归一化后的单行文本。
    """
    s = fullwidth_to_halfwidth(text or "")
    s = to_lowercase(s)
    s = s.replace("（", "(").replace("）", ")")
    s = s.replace("【", "[").replace("】", "]")
    s = _PUNCT_TO_SPACE_RE.sub(" ", s)
    return collapse_whitespace(s)


def _remove_bracket_content(text: str) -> str:
    """删除括号及其中说明。

    示例:
        - ``"john smith (pi)"`` -> ``"john smith"``

    Args:
        text: 待处理字符串。

    Returns:
        去除括号块后的文本。
    """
    s = _BRACKET_CONTENT_RE.sub(" ", text or "")
    s = s.replace("(", " ").replace(")", " ")
    s = s.replace("[", " ").replace("]", " ")
    return collapse_whitespace(s)


def _remove_digits(text: str) -> str:
    """删除数字编号。

    示例:
        - ``"john smith 123"`` -> ``"john smith"``

    Args:
        text: 待处理字符串。

    Returns:
        去除数字后的文本。
    """
    return collapse_whitespace(_ASCII_DIGITS_RE.sub(" ", text or ""))


def _is_institution_only_name(text: str) -> bool:
    """判断文本是否整体为机构名而非研究者姓名。

    若文本形如「姓名 + 机构尾」（如 ``smo sarah cannon research inst``），
    剥离机构短语后仍剩不少于 2 个非机构词时，不视为纯机构名。

    示例:
        - ``"sheba medical center"`` -> ``True``
        - ``"smo sarah cannon research inst"`` -> ``False``
        - ``"alexander spira"`` -> ``False``

    Args:
        text: 已完成基础归一的文本。

    Returns:
        命中机构专用模式时为 ``True``。
    """
    s = (text or "").strip()
    if not s or not _INSTITUTION_ONLY_RE.match(s):
        return False

    prefix = _strip_institution_tail(s)
    name_words = [
        word
        for word in _filter_words(prefix, drop=_ROLE_NOISE_WORDS).split()
        if word not in _TRAILING_INSTITUTION_WORDS
    ]
    if len(name_words) >= 2:
        return False
    return True


def _filter_words(text: str, *, drop: frozenset[str]) -> str:
    """按单词剔除指定集合中的噪声词。

    Args:
        text: 待处理字符串。
        drop: 需要剔除的单词集合（小写）。

    Returns:
        过滤后的文本。
    """
    words = [word for word in re.findall(r"[a-z]+", text or "") if word not in drop]
    return collapse_whitespace(" ".join(words))


def _strip_institution_tail(text: str) -> str:
    """按机构尾部短语截断，保留研究者姓名前缀。

    示例:
        - ``"smo sarah cannon research inst"`` -> ``"smo sarah cannon"``
        - ``"sarah cannon medical center"`` -> ``"sarah cannon"``

    Args:
        text: 待处理字符串。

    Returns:
        截断机构尾部后的文本。
    """
    s = (text or "").strip()
    if not s:
        return ""

    lowered = s.lower()
    changed = True
    while changed:
        changed = False
        for phrase in _INSTITUTION_TAIL_PHRASES:
            if lowered.endswith(phrase):
                s = s[: -len(phrase)].strip()
                lowered = s.lower()
                changed = True
                break
    return s


def _strip_trailing_institution_words(text: str) -> str:
    """剔除尾部连续的纯机构单词，保留姓名主体。

    仅在机构尾部短语已剥离后调用，避免误伤 ``de`` / ``van`` 等姓名介词。

    示例:
        - ``"sarah cannon research"`` -> ``"sarah cannon"``

    Args:
        text: 待处理字符串。

    Returns:
        去除尾部机构词后的文本。
    """
    words = [part for part in collapse_whitespace(text).split(" ") if part]
    while words and words[-1] in _TRAILING_INSTITUTION_WORDS:
        words.pop()
    return collapse_whitespace(" ".join(words))


def _is_placeholder(text: str) -> bool:
    """判断清洗结果是否为无有效研究者姓名的占位值。

    示例:
        - ``"na"`` -> ``True``
        - ``"john smith"`` -> ``False``

    Args:
        text: 清洗后的候选文本。

    Returns:
        属于占位值时返回 ``True``。
    """
    return collapse_whitespace(text or "").lower() in _PLACEHOLDER_VALUES


def _clean_eng_pure_core(text: str) -> str:
    """英文研究者姓名清洗核心流水线。"""
    s = _normalize_base(text)
    if not s:
        return ""
    if _is_institution_only_name(s):
        return ""

    s = _remove_bracket_content(s)
    s = _remove_digits(s)
    s = _filter_words(s, drop=_TITLE_WORDS)
    s = _filter_words(s, drop=_ROLE_NOISE_WORDS)
    s = _strip_institution_tail(s)
    s = _filter_words(s, drop=_ROLE_NOISE_WORDS)
    s = _strip_trailing_institution_words(s)

    if _is_placeholder(s):
        return ""
    if _is_institution_only_name(s):
        return ""
    return s


def clean_eng_pure_name(text: str | None) -> str:
    """纯英文研究者名清洗统一入口。

    说明:
    - 供 ``8_eng_pure_cleansing`` worker 写回 ``clean_name`` 前调用。
    - 输入通常已由 ``normalize_name`` 处理为小写 ``[a-z ]`` 文本。
    - 清洗后若为空，worker 会据 ``classify_name`` 将 ``category`` 调整为 ``none_lang``。

    示例:
        - ``"dr john smith phd"`` -> ``"john smith"``
        - ``"professor anna lee"`` -> ``"anna lee"``
        - ``"dani castillo md"`` -> ``"dani castillo"``
        - ``"dr anon"`` / ``"na"`` / ``"n a"`` -> ``""``
        - ``"novartis pharmaceuticals"`` / ``"investigator"`` -> ``""``
        - ``"smo sarah cannon research inst"`` -> ``"sarah cannon"``
        - ``"sheba medical center"`` -> ``""``
        - ``"alexander spira"`` -> ``"alexander spira"``（保持不变）
        - ``None`` -> ``""``

    Args:
        text: 待清洗名称，通常为数据库中的 ``clean_name``；``None`` 时返回空串。

    Returns:
        清洗后的英文研究者名；无有效姓名时返回空串。
    """
    if text is None:
        return ""
    return _clean_eng_pure_core(str(text))
