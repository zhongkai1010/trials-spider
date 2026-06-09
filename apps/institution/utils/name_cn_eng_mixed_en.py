"""CN_ENG_MIXED 英文类清洗（无汉字、含拉丁字母路径）。

供 ``name_cn_eng_mixed.clean_cn_eng_mixed_name`` 路由调用。
"""

from __future__ import annotations

import re

from common.name_normalize import normalize_name

_LEADING_PAREN_RE = re.compile(r"^\(\s*([a-z0-9](?:\s+[a-z0-9]){0,8}|[a-z0-9]{1,16})\s*\)\s*")
_ORPHAN_CLOSING_PAREN_RE = re.compile(r"\s*\)+\s*$")
_LEGAL_SUFFIX_RE = re.compile(
    r"\b("
    r"inc|incorporated|llc|ltd|limited|corp|corporation|co|company|"
    r"gmbh|ag|sa|sas|srl|spa|plc|pte|pty|bv|nv|oy|ab|as|aps|"
    r"pc|pa"
    r")\b\.?\s*$",
    re.IGNORECASE,
)
_DEPARTMENT_TAIL_RE = re.compile(
    r"\s+("
    r"department|dept|division|unit|ward|service|servicio|servico|"
    r"chair|section|program|trial site|study site|clinical trial center"
    r")\b.*$",
    re.IGNORECASE,
)
_DBA_TAIL_RE = re.compile(r"\s+\b(dba|formerly known as|formerly|a division of)\b.*$", re.IGNORECASE)
_CAMPUS_TAIL_RE = re.compile(r"\s+\b(first|second|third|main|north|south|east|west)\s+campus\b.*$", re.IGNORECASE)
_TRAILING_PAREN_SUFFIX_RE = re.compile(r"\s*\([^()]*\)\s*$")
_INNER_PAREN_ABBR_RE = re.compile(r"\s*\(\s*[a-z](?:\s*[a-z0-9]){0,12}\s*\)\s*")
_NO_NUMBER_RE = re.compile(r"\b(no|nr|number)\s+[0-9]+\b", re.IGNORECASE)
_LEADING_NUMBER_RE = re.compile(r"^[0-9]+\s+")
_TRAILING_NUMBER_RE = re.compile(r"\s+[0-9]+\s*$")
_DIGIT_RE = re.compile(r"[0-9]+")

_SYMBOL_TRANSLATION = str.maketrans(
    {
        "\u00df": "ss",
        "\u03b2": "ss",
        "\u2018": " ",
        "\u2019": " ",
        "\u201a": " ",
        "\u201b": " ",
        "\u2032": " ",
        "\u02b9": " ",
        "\u02bc": " ",
    }
)

_CORE_PHRASES: tuple[str, ...] = (
    "university hospital",
    "universitario hospital",
    "universitair ziekenhuis",
    "medical center",
    "medical centre",
    "cancer center",
    "cancer centre",
    "oncology center",
    "oncology centre",
    "clinical center",
    "clinical centre",
    "health sciences center",
    "health sciences centre",
    "healthcare system",
    "health care system",
    "research institute",
    "hospital",
    "hospitals",
    "clinic",
    "clinics",
    "institute",
    "centre hospitalier",
    "centro hospitalario",
    "szpital",
    "ospedale",
    "klinikum",
    "ziekenhuis",
)


def clean_en_name(original: str, text: str) -> str:
    """英文类清洗入口（无汉字、含拉丁字母）。

    Args:
        original: 调用方传入的原始字符串。
        text: 去首尾空白后的工作副本。

    Returns:
        清洗结果。

    Example:
        - ``"(nsabp) abington memorial hospital"`` -> ``"abington memorial hospital"``
        - ``"(hua) (hospital de txagorritxu)"`` -> ``"hospital de txagorritxu"``
        - ``"baptist health medical group oncology llc )"`` -> ``"baptist health medical group oncology"``
    """
    _ = original
    # 统一大小写、符号、重音字符与空白。
    result = normalize_name(text)
    # 归一英文路径中 normalize_name 未覆盖的特殊字母/撇号。
    result = _normalize_en_symbols(result)
    # 去掉开头括号内的研究组织/集团缩写。
    result = _strip_leading_parenthesized_prefix(result)
    # 去掉包裹全文的外层括号。
    result = _strip_wrapping_parentheses(result)
    # 去掉末尾孤立的右括号。
    result = _strip_orphan_closing_paren(result)
    # 左括号未闭合时按左括号截断。
    result = _strip_orphan_opening_paren(result)
    # 去掉末尾括号内的缩写或备注。
    result = _strip_trailing_paren_suffix(result)
    # 去掉名称中间的短括号缩写。
    result = _strip_inner_parenthesized_abbr(result)
    # 去掉 dba / formerly 等工商说明尾巴。
    result = _strip_dba_tail(result)
    # 去掉科室、病区、研究项目等尾部说明。
    result = _strip_department_tail(result)
    # 去掉明确的 campus 尾部说明。
    result = _strip_campus_tail(result)
    # 去掉尾部法人/公司类型后缀。
    result = _strip_legal_suffix(result)
    # 按核心机构关键词截断，保留主体名称。
    result = _truncate_after_core_phrase(result)
    # 去掉英文编号噪声。
    result = _strip_number_noise(result)
    # 截断后再次去掉可能暴露出的法人/公司类型后缀。
    result = _strip_legal_suffix(result)
    # 收尾清理残留括号与空白。
    result = _strip_outer_noise(result)
    return result or text


def _normalize_en_symbols(text: str) -> str:
    """归一英文路径中常见的特殊字母和撇号。

    Example:
        - ``"hospital vall d′hebron"`` -> ``"hospital vall d hebron"``
        - ``"universitatsklinikum gieβen"`` -> ``"universitatsklinikum giessen"``
    """
    return " ".join(text.translate(_SYMBOL_TRANSLATION).split())


def _strip_leading_parenthesized_prefix(text: str) -> str:
    """去除开头括号内的研究组织/集团缩写。

    Example:
        - ``"(nsabp) abington memorial hospital"`` -> ``"abington memorial hospital"``
        - ``"(g i r i ) gi research institute"`` -> ``"gi research institute"``
    """
    result = text
    while True:
        match = _LEADING_PAREN_RE.match(result)
        if not match:
            return result
        remainder = result[match.end() :].strip()
        if not remainder:
            return result
        result = remainder


def _strip_wrapping_parentheses(text: str) -> str:
    """若全文被一组括号包裹，去掉外层括号。

    Example:
        - ``"(hospital de txagorritxu)"`` -> ``"hospital de txagorritxu"``
    """
    result = text.strip()
    while result.startswith("(") and result.endswith(")") and _is_wrapped_by_single_paren_pair(result):
        inner = result[1:-1].strip()
        if not inner:
            return result
        result = inner
    return result


def _is_wrapped_by_single_paren_pair(text: str) -> bool:
    """判断文本是否整体被最外层一对括号包裹。

    Example:
        - ``"(hospital de txagorritxu)"`` -> ``True``
        - ``"(hua) hospital de txagorritxu"`` -> ``False``
    """
    depth = 0
    for index, char in enumerate(text):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0 and index != len(text) - 1:
                return False
            if depth < 0:
                return False
    return depth == 0


def _strip_orphan_closing_paren(text: str) -> str:
    """去除末尾多余右括号。

    Example:
        - ``"baptist health medical group oncology llc )"`` -> ``"baptist health medical group oncology llc"``
    """
    if text.endswith(")") and "(" not in text:
        return _ORPHAN_CLOSING_PAREN_RE.sub("", text).strip()
    return text


def _strip_orphan_opening_paren(text: str) -> str:
    """若含左括号且无右括号，按左括号截断。

    Example:
        - ``"national cancer center (east"`` -> ``"national cancer center"``
        - ``"national cancer center (east)"`` -> ``"national cancer center (east)"``
    """
    if "(" in text and ")" not in text:
        return text.split("(", 1)[0].strip()
    return text


def _strip_trailing_paren_suffix(text: str) -> str:
    """去掉末尾括号说明。

    Example:
        - ``"centre hospitalier de l universite de montreal (chum)"`` -> ``"centre hospitalier de l universite de montreal"``
    """
    return _TRAILING_PAREN_SUFFIX_RE.sub("", text).strip()


def _strip_inner_parenthesized_abbr(text: str) -> str:
    """去掉名称中间的短括号缩写。

    Example:
        - ``"irccs istituto europeo di oncologia (ieo) emato oncologia"`` -> ``"irccs istituto europeo di oncologia emato oncologia"``
        - ``"centro integral oncologico clara campal (ciocc) direccion medica"`` -> ``"centro integral oncologico clara campal direccion medica"``
    """
    return " ".join(_INNER_PAREN_ABBR_RE.sub(" ", text).split())


def _strip_dba_tail(text: str) -> str:
    """去掉 dba / formerly 等工商说明尾巴。

    Example:
        - ``"pinnaclehealth hospitals dba pinnaclehealth cancer institute"`` -> ``"pinnaclehealth hospitals"``
        - ``"abc hospital formerly known as old hospital"`` -> ``"abc hospital"``
    """
    return _DBA_TAIL_RE.sub("", text).strip()


def _strip_department_tail(text: str) -> str:
    """去掉科室、病区、研究项目等尾部说明。

    Example:
        - ``"hospital universitario 12 de octubre service of oncology"`` -> ``"hospital universitario 12 de octubre"``
        - ``"saint petersburg med university chair of ophthalmology"`` -> ``"saint petersburg med university"``
    """
    return _DEPARTMENT_TAIL_RE.sub("", text).strip()


def _strip_campus_tail(text: str) -> str:
    """去掉明确的 campus 尾部说明。

    Example:
        - ``"swedish cancer institute first hill campus"`` -> ``"swedish cancer institute"``
        - ``"university hospital main campus research unit"`` -> ``"university hospital"``
    """
    return _CAMPUS_TAIL_RE.sub("", text).strip()


def _strip_legal_suffix(text: str) -> str:
    """去掉英文机构名尾部法人/公司类型后缀。

    Example:
        - ``"columbus oncology and hematology associates inc"`` -> ``"columbus oncology and hematology associates"``
        - ``"baptist health medical group oncology llc"`` -> ``"baptist health medical group oncology"``
    """
    result = text.strip()
    while True:
        cleaned = _LEGAL_SUFFIX_RE.sub("", result).strip()
        if cleaned == result or not cleaned:
            return result
        result = cleaned


def _truncate_after_core_phrase(text: str) -> str:
    """按核心机构关键词截断，保留关键词本身。

    该规则仅在关键词前有实际主体时生效，避免 ``hospital de txagorritxu`` 这类以
    ``hospital`` 开头的名称被错误截短为 ``hospital``。

    Example:
        - ``"kaiser permanente medical center sacramento"`` -> ``"kaiser permanente medical center"``
        - ``"cleveland clinic cancer center fairview hospital"`` -> ``"cleveland clinic cancer center"``
        - ``"hospital de txagorritxu"`` -> ``"hospital de txagorritxu"``
    """
    lower = text.lower()
    for phrase in _CORE_PHRASES:
        match = re.search(rf"\b{re.escape(phrase)}\b", lower)
        if not match or match.start() == 0:
            continue
        return text[: match.end()].strip()
    return text


def _strip_number_noise(text: str) -> str:
    """去掉英文机构名中的编号噪声。

    仅处理常见编号形态；若数字仍在主体中间（如 ``hospital universitario 12 de octubre``），
    保留原样，避免误伤正式机构名。

    Example:
        - ``"knmu rh no 1"`` -> ``"knmu rh"``
        - ``"311 gatesville medical centre"`` -> ``"gatesville medical centre"``
        - ``"city consultative and diagnostic centre no 1"`` -> ``"city consultative and diagnostic centre"``
        - ``"hospital universitario 12 de octubre"`` -> ``"hospital universitario 12 de octubre"``
    """
    result = _NO_NUMBER_RE.sub("", text).strip()
    result = _LEADING_NUMBER_RE.sub("", result).strip()
    result = _TRAILING_NUMBER_RE.sub("", result).strip()
    if _DIGIT_RE.search(result):
        return text
    return " ".join(result.split())


def _strip_outer_noise(text: str) -> str:
    """收尾清理残留括号与空白。

    Example:
        - ``" hospital de txagorritxu ) "`` -> ``"hospital de txagorritxu"``
        - ``"(gi research institute"`` -> ``"gi research institute"``
    """
    return text.strip(" ()").strip()
