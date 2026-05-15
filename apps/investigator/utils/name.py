"""研究者名称相关工具：规范化、分类、中英混合清洗辅助函数.

典型用法：
- 全表入库前先做 ``normalize_name``；
- ``cn_eng_mixed`` 等 worker 可在规范化后再调用 ``process_name_for_cn_eng_mixed_cleansing``
  做二次处理（当前含去英文字母、去数字等）。
"""

import re

import zhconv


def fullwidth_to_halfwidth(text: str) -> str:
    """将全角字符转换为半角字符。

    转换范围：全角字母、数字、空格、标点符号等。

    Args:
        text: 原始文本。

    Returns:
        转换后的字符串；空输入返回 ``""``.

    Examples:
        - ``"ＡＢＣ"`` -> ``"ABC"``
        - ``"（）"`` -> ``"()"``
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

    Args:
        text: 原始文本。

    Returns:
        简体字符串；空输入返回 ``""``.

    Examples:
        - ``"臺北醫院"`` -> ``"台北医院"``（依赖 ``zhconv``）
    """
    if not text:
        return ""
    if zhconv:
        return zhconv.convert(text, "zh-cn")
    return text


def to_lowercase(text: str) -> str:
    """英文统一转小写。

    Args:
        text: 原始文本。

    Returns:
        ``text.lower()``；空输入返回 ``""``.

    Examples:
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

    Args:
        text: 原始文本。

    Returns:
        替换后的字符串；空输入返回 ``""``.

    Examples:
        - ``"北京/协和"`` -> ``"北京 协和"``
    """
    if not text:
        return ""
    for symbol in _SYMBOLS_TO_SPACE:
        text = text.replace(symbol, " ")
    return text


def collapse_whitespace(text: str) -> str:
    """去除首尾空格，并将连续多个空白字符合并为单个空格。

    Args:
        text: 原始文本。

    Returns:
        折叠空白后的字符串；空输入返回 ``""``.

    Examples:
        - ``"  北京   协和  "`` -> ``"北京 协和"``
    """
    if not text:
        return ""
    return re.sub(r"\s+", " ", text.strip())


# clean_name 收尾：问号/冒号/分号/直引与弯引/带圈数字等（半角与全角常见形）
_CLEAN_NAME_SPECIAL_SYMBOLS_RE = re.compile(
    "["
    "\u003f\uff1f"  # ? ？
    "\u003a\uff1a"  # : ：
    "\u003b\uff1b"  # ; ；
    "\u0022\u201c\u201d\u301d\u301e\uff02"  # " "" ''
    "\u0027\u2018\u2019\uff07\u201b"  # ' ‘ ’
    "\u2460-\u2473\u24ea"  # ①–⑳ ⓪
    "]"
)


def strip_clean_name_special_symbols(text: str) -> str:
    """去掉名称中的常见杂符号（问号、冒号、分号、引号、带圈数字等）。

    用于纯中文清洗收尾：不影响汉字与常规空白语义；后续可再经 ``collapse_whitespace`` 折叠。

    Args:
        text: 原始文本。

    Returns:
        去掉匹配字符后的字符串；空输入返回 ``""``.

    Examples:
        - ``"张?三：①"`` -> ``"张三"``
    """
    if not text:
        return ""
    return _CLEAN_NAME_SPECIAL_SYMBOLS_RE.sub("", text)


def remove_space_between_single_cn_chars(text: str) -> str:
    """若文本仅有一个空格且空格两侧都是单个中文字符，则去掉该空格。

    Args:
        text: 原始文本。

    Returns:
        处理后的文本。

    Examples:
        - ``"张 三"`` -> ``"张三"``
        - ``"张 三 四"`` -> ``"张 三 四"``（不满足仅一个空格）
    """
    s = (text or "").strip()
    if s.count(" ") != 1:
        return s
    if re.fullmatch(r"[\u4e00-\u9fff] [\u4e00-\u9fff]", s):
        return s.replace(" ", "")
    return s


def remove_trial_institution_terms(name: str) -> str:
    """移除名称中的常见噪声词（研究者场景可配置词表）。

    Args:
        name: 原始名称。

    Returns:
        去掉配置词后的 ``strip`` 结果。

    Examples:
        - 若词表含 ``"导师"``：``"张三导师"`` -> ``"张三"``
    """
    s = (name or "").strip()
    if not s:
        return ""
    for term in (
        "中西医结合临床硕士学位",
        "临床医学学士学士",
        "传染病和流行病学",
        "生物医学工程博士",
        "精神医学专业博士",
        " 药物分析博士",
        "外科学医学博士",
        "心血管内科博士",
        "中医内科硕士",
        "临床医学学士",
        "公共卫生专业",
        "医学本科药学",
        "医学检验学士",
        "卫生事业管理",
        "循证医学博士",
        "流行病学硕士",
        "疾病控制硕士",
        "精神医学博士",
        "预防医学硕士",
        "中医学博士",
        "中药学博士",
        "中西医结合",
        "主要研究者",
        "全国协调人",
        "内外全科医",
        "副主任医师",
        "医院管理学",
        "国家协调者",
        "工程院院士",
        "统计学本科",
        "肿瘤学博士",
        "药代动力学",
        "麻醉学博士",
        "麻醉学硕士",
        "主任医师",
        "主任药师",
        "公共卫生",
        "医学博主",
        "医学博士",
        "医学本科",
        "大学本科",
        "指导老师",
        "疾病控制",
        "精神病学",
        "药学学士",
        "药学本科",
        "内科学",
        "副教授",
        "无学位",
        "研究生",
        "药理学",
        "中国",
        "医学",
        "博士",
        "学位",
        "学历",
        "导师",
        "教授",
        "学士",
        "本科",
        "硕士",
    ):
        s = s.replace(term, "")
    return s.strip()


def chinese_number_to_arabic(text: str) -> str:
    """将中文数字字符逐个替换为阿拉伯数字（单字映射，不做进位语义）。

    Args:
        text: 原始文本。

    Returns:
        替换后的字符串；空输入返回 ``""``.

    Examples:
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


def normalize_name(name: str) -> str:
    """规范化名称（与 institution 侧一致）。

    Args:
        name: 原始名称；空或仅空白时返回 ``""``.

    Returns:
        繁简转换、全角转半角、小写、符号处理、空白折叠、噪声词移除后的字符串。

    Examples:
        - ``"臺北協和醫院"`` -> ``"台北协和医院"``（繁转简等）
        - ``"Ａｂｃ医院"`` -> ``"abc医院"``（全角字母转半角并小写）
    """
    if not name:
        return ""
    text = traditional_to_simplified(name)
    text = fullwidth_to_halfwidth(text)
    text = to_lowercase(text)
    text = replace_symbols_with_space(text)
    text = collapse_whitespace(text)
    text = remove_trial_institution_terms(text)
    return text


def remove_ascii_letters(text: str) -> str:
    """删除字符串中的英文字母（仅 ``A``-``Z`` / ``a``-``z``）。

    数字、中文、标点、空格等均保留；用于中英混合名称里去掉英文片段。

    Args:
        text: 任意名称片段；为 ``None`` 时按空串处理。

    Returns:
        去掉所有英文字母后的字符串（中间不自动压缩空白）。

    Examples:
        - ``"肖英莲 (组长单位pi)"`` -> ``"肖英莲 (组长单位)"``（``pi`` 被删）
        - ``"ABC医院"`` -> ``"医院"``
        - ``"张三"`` -> ``"张三"``（无字母则不变）
    """
    s = "" if text is None else str(text)
    return re.sub(r"[A-Za-z]", "", s)


def remove_ascii_digits(text: str) -> str:
    """删除字符串中的阿拉伯数字（半角 ``0``-``9`` 与全角 ``０``-``９``）。

    英文字母、中文、标点、空格等均保留。

    Args:
        text: 任意名称片段；为 ``None`` 时按空串处理。

    Returns:
        去掉数字后的字符串（中间不自动压缩空白）。

    Examples:
        - ``"第3人民医院"`` -> ``"第人民医院"``（半角数字）
        - ``"第３人民"`` -> ``"第人民"``（全角数字 U+FF13）
        - ``"张三"`` -> ``"张三"``（无数字则不变）
    """
    s = "" if text is None else str(text)
    return re.sub(r"[0-9\uFF10-\uFF19]", "", s)


def process_name_for_cn_eng_mixed_cleansing(clean_name: str) -> str:
    """``cn_eng_mixed`` worker 对 ``clean_name`` 的二次处理（宜在 ``normalize_name`` 之后调用）。

    当前规则顺序：
    1. 删除全部英文字母（``remove_ascii_letters``）
    2. 删除半角/全角阿拉伯数字（``remove_ascii_digits``）
    3. 首尾 ``strip``

    后续可在本函数内串联更多规则，无需改各 worker 的调用点。

    Args:
        clean_name: 已规范化或待写库的 clean_name。

    Returns:
        处理后的字符串。

    Examples:
        - 输入 ``"肖英莲 (组长单位pi)"`` -> 输出 ``"肖英莲 (组长单位)"``（字母删除，括号保留）
        - 输入 ``"王五2"`` -> 输出 ``"王五"``（数字删除）
        - 输入 ``"  Li  某某  "`` -> 输出 ``"某某"``（删字母后 ``strip`` 去掉首尾空白）
    """
    s = remove_ascii_letters(clean_name)
    s = remove_ascii_digits(s)
    return s.strip()


def is_cn_and_parens_only(text: str) -> bool:
    """判断文本是否仅由中文字符、括号（半角/全角）以及空白组成。

    Args:
        text: 待检测文本。

    Returns:
        满足约束为 ``True``，否则 ``False``；空串为 ``False``.

    Examples:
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

    Args:
        name: 待分类名称。

    Returns:
        ``cn_pure`` | ``eng_pure`` | ``cn_eng_mixed`` | ``none_lang`` 之一。

    Examples:
        - ``"北京协和医院"`` -> ``"cn_pure"``
        - ``"北京协和医院（分院）"`` -> ``"cn_eng_mixed"``（含括号）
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
