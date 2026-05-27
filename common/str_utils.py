"""通用字符串/取值工具。"""

import re
from typing import Optional

import zhconv


def val(s: Optional[str]) -> Optional[str]:
    """空字符串视为 None。"""
    if s is None:
        return None
    t = str(s).strip()
    return t if t else None


def prefer(new: Optional[str], old: Optional[str]) -> Optional[str]:
    """有值优先：新值非空则用新值，否则用旧值。"""
    return new if val(new) else old


def prefer_value(new: Optional[str], old: Optional[str]) -> Optional[str]:
    """有值优先：新值非空则用新值，否则用旧值。"""
    if new is not None and str(new).strip() != "":
        return new if isinstance(new, str) else str(new)
    return old


def escape_like(value: str) -> str:
    """转义 LIKE 模式中的特殊字符（%/_/\\）。"""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def fullwidth_to_halfwidth(text: str) -> str:
    """将全角字符转换为半角字符。

    转换范围：全角字母、数字、空格、标点符号等。

    Examples:
        - ``"Ａｂｃ１２３"`` -> ``"Abc123"``
        - ``"（），。"`` -> ``"(),."``
    """
    if not text:
        return ""

    result = []
    for char in text:
        code = ord(char)
        if 0xFF21 <= code <= 0xFF3A:
            result.append(chr(code - 0xFEE0))
        elif 0xFF41 <= code <= 0xFF5A:
            result.append(chr(code - 0xFEE0))
        elif 0xFF10 <= code <= 0xFF19:
            result.append(chr(code - 0xFEE0))
        elif code == 0x3000:
            result.append(" ")
        elif code == 0xFF01:
            result.append("!")
        elif code == 0xFF02:
            result.append('"')
        elif code == 0xFF03:
            result.append("#")
        elif code == 0xFF04:
            result.append("$")
        elif code == 0xFF05:
            result.append("%")
        elif code == 0xFF06:
            result.append("&")
        elif code == 0xFF07:
            result.append("'")
        elif code == 0xFF08:
            result.append("(")
        elif code == 0xFF09:
            result.append(")")
        elif code == 0xFF0A:
            result.append("*")
        elif code == 0xFF0B:
            result.append("+")
        elif code == 0xFF0C:
            result.append(",")
        elif code == 0xFF0D:
            result.append("-")
        elif code == 0xFF0E:
            result.append(".")
        elif code == 0xFF0F:
            result.append("/")
        elif code == 0xFF1A:
            result.append(":")
        elif code == 0xFF1B:
            result.append(";")
        elif code == 0xFF1C:
            result.append("<")
        elif code == 0xFF1D:
            result.append("=")
        elif code == 0xFF1E:
            result.append(">")
        elif code == 0xFF1F:
            result.append("?")
        elif code == 0xFF20:
            result.append("@")
        elif code == 0xFF3B:
            result.append("[")
        elif code == 0xFF3C:
            result.append("\\")
        elif code == 0xFF3D:
            result.append("]")
        elif code == 0xFF3E:
            result.append("^")
        elif code == 0xFF3F:
            result.append("_")
        elif code == 0xFF40:
            result.append("`")
        elif code == 0xFF5B:
            result.append("{")
        elif code == 0xFF5C:
            result.append("|")
        elif code == 0xFF5D:
            result.append("}")
        elif code == 0xFF5E:
            result.append("~")
        else:
            result.append(char)

    return "".join(result)


def traditional_to_simplified(text: str) -> str:
    """繁体中文转换为简体中文。

    Example:
        - ``"臺北醫院"`` -> ``"台北医院"``
    """
    if not text:
        return ""
    if zhconv:
        return zhconv.convert(text, "zh-cn")
    return text


def to_lowercase(text: str) -> str:
    """英文统一转小写。

    Example:
        - ``"Beijing HOSPITAL"`` -> ``"beijing hospital"``
    """
    if not text:
        return ""
    return text.lower()


_SYMBOLS_TO_SPACE = (
    "[",
    "]",
    "{",
    "}",
    "<",
    ">",
    ",",
    "\u3001",
    ".",
    "\u00b7",
    "\u2022",
    "\u2026",
    ":",
    ";",
    "?",
    "!",
    '"',
    "'",
    "/",
    "\\",
    "|",
    "-",
    "\u2013",
    "_",
    "#",
    "*",
    "~",
    "%",
    "+",
    "=",
    "@",
    "$",
    "&",
    "^",
    "`",
)


def replace_symbols_with_space(text: str) -> str:
    """将标点、分隔符等特殊符号替换为空格。

    Example:
        - ``"北京/协和"`` -> ``"北京 协和"``
    """
    if not text:
        return ""
    for symbol in _SYMBOLS_TO_SPACE:
        text = text.replace(symbol, " ")
    return text


def collapse_whitespace(text: str) -> str:
    """去除首尾空格，并将连续多个空白字符合并为单个空格。

    Example:
        - ``"  北京   协和  医院  "`` -> ``"北京 协和 医院"``
    """
    if not text:
        return ""
    return re.sub(r"\s+", " ", text.strip())


def chinese_number_to_arabic(text: str) -> str:
    """将中文数字字符逐个替换为阿拉伯数字。

    仅做单字符映射替换，不处理"十二"→"12"等组合语义转换。

    Example:
        - ``"第一人民医院"`` -> ``"第1人民医院"``
    """
    if not text:
        return ""

    cn_to_arabic = {
        "一": "1",
        "壹": "1",
        "二": "2",
        "贰": "2",
        "三": "3",
        "叁": "3",
        "四": "4",
        "肆": "4",
        "五": "5",
        "伍": "5",
        "六": "6",
        "陆": "6",
        "七": "7",
        "柒": "7",
        "八": "8",
        "捌": "8",
        "九": "9",
        "玖": "9",
        "十": "10",
        "拾": "10",
    }

    result = []
    for ch in text:
        result.append(cn_to_arabic.get(ch, ch))
    return "".join(result)


def arabic_number_to_chinese(text: str) -> str:
    """将阿拉伯数字字符逐个替换为中文数字。

    与 ``chinese_number_to_arabic`` 互为反向操作，单字符映射替换。
    "10"→"十"（双字符映射）。

    Example:
        - ``"第1人民医院"`` -> ``"第一人民医院"``
    """
    if not text:
        return ""

    arabic_to_cn = {
        "1": "一",
        "2": "二",
        "3": "三",
        "4": "四",
        "5": "五",
        "6": "六",
        "7": "七",
        "8": "八",
        "9": "九",
        "0": "〇",
        "10": "十",
    }

    result = []
    i = 0
    while i < len(text):
        if i + 1 < len(text) and text[i : i + 2] in arabic_to_cn:
            result.append(arabic_to_cn[text[i : i + 2]])
            i += 2
        else:
            result.append(arabic_to_cn.get(text[i], text[i]))
            i += 1
    return "".join(result)


def is_cn_and_parens_only(text: str) -> bool:
    """判断文本是否仅由中文字符、括号（半角/全角）以及空白组成。

    Example:
        - ``"北京（协和）"`` -> ``True``
        - ``"北京A"`` -> ``False``
    """
    if not text:
        return False

    for ch in text:
        if ch.isspace():
            continue
        if "\u4e00" <= ch <= "\u9fff":
            continue
        if ch in ("(", ")", "\uff08", "\uff09"):
            continue
        return False

    return True


def classify_name(name: str) -> str:
    """根据名称内容分类。

    Returns:
        ``cn_pure`` | ``eng_pure`` | ``cn_eng_mixed`` | ``none_lang`` 之一。

    Example:
        - ``"北京协和医院"`` -> ``"cn_pure"``
        - ``"北京协和医院（分院）"`` -> ``"cn_eng_mixed"``
        - ``"Beijing Hospital"`` -> ``"eng_pure"``
        - ``"---"`` -> ``"none_lang"``
    """
    if not name:
        return "none_lang"

    has_chinese = bool(re.search(r"[\u4e00-\u9fff]", name))
    has_alpha_or_digit = bool(re.search(r"[a-zA-Z0-9]", name))
    has_parens = bool(re.search(r"[()\uff08\uff09]", name))

    if has_chinese:
        if has_alpha_or_digit or has_parens:
            return "cn_eng_mixed"
        return "cn_pure"
    if has_alpha_or_digit:
        return "eng_pure"
    return "none_lang"
