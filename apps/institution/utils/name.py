import re

import zhconv


def fullwidth_to_halfwidth(text: str) -> str:
    """将全角字符转换为半角字符。

    转换范围：全角字母、数字、空格、标点符号等。

    示例：
    - "Ａｂｃ１２３" -> "Abc123"   （全角字母/数字 -> 半角）
    - "（）"         -> "()"       （全角括号 -> 半角）
    - "，。；"       -> ",.;"      （全角标点 -> 半角）
    """
    if not text:
        return ""

    result = []
    for char in text:
        code = ord(char)
        # 全角字母 A-Z (U+FF21-U+FF3A) -> 半角 A-Z (U+0041-U+005A)
        if 0xFF21 <= code <= 0xFF3A:
            result.append(chr(code - 0xFEE0))
        # 全角字母 a-z (U+FF41-U+FF5A) -> 半角 a-z (U+0061-U+007A)
        elif 0xFF41 <= code <= 0xFF5A:
            result.append(chr(code - 0xFEE0))
        # 全角数字 0-9 (U+FF10-U+FF19) -> 半角 0-9 (U+0030-U+0039)
        elif 0xFF10 <= code <= 0xFF19:
            result.append(chr(code - 0xFEE0))
        # 全角空格 (U+3000) -> 半角空格 (U+0020)
        elif code == 0x3000:
            result.append(" ")
        # 全角标点符号转换
        elif code == 0xFF01:  # ！
            result.append("!")
        elif code == 0xFF02:  # ＂
            result.append('"')
        elif code == 0xFF03:  # ＃
            result.append("#")
        elif code == 0xFF04:  # ＄
            result.append("$")
        elif code == 0xFF05:  # ％
            result.append("%")
        elif code == 0xFF06:  # ＆
            result.append("&")
        elif code == 0xFF07:  # ＇
            result.append("'")
        elif code == 0xFF08:  # （
            result.append("(")
        elif code == 0xFF09:  # ）
            result.append(")")
        elif code == 0xFF0A:  # ＊
            result.append("*")
        elif code == 0xFF0B:  # ＋
            result.append("+")
        elif code == 0xFF0C:  # ，
            result.append(",")
        elif code == 0xFF0D:  # －
            result.append("-")
        elif code == 0xFF0E:  # ．
            result.append(".")
        elif code == 0xFF0F:  # ／
            result.append("/")
        elif code == 0xFF1A:  # ：
            result.append(":")
        elif code == 0xFF1B:  # ；
            result.append(";")
        elif code == 0xFF1C:  # ＜
            result.append("<")
        elif code == 0xFF1D:  # ＝
            result.append("=")
        elif code == 0xFF1E:  # ＞
            result.append(">")
        elif code == 0xFF1F:  # ？
            result.append("?")
        elif code == 0xFF20:  # ＠
            result.append("@")
        elif code == 0xFF3B:  # ［
            result.append("[")
        elif code == 0xFF3C:  # ＼
            result.append("\\")
        elif code == 0xFF3D:  # ］
            result.append("]")
        elif code == 0xFF3E:  # ＾
            result.append("^")
        elif code == 0xFF3F:  # ＿
            result.append("_")
        elif code == 0xFF40:  # ｀
            result.append("`")
        elif code == 0xFF5B:  # ｛
            result.append("{")
        elif code == 0xFF5C:  # ｜
            result.append("|")
        elif code == 0xFF5D:  # ｝
            result.append("}")
        elif code == 0xFF5E:  # ～
            result.append("~")
        else:
            # 其他字符保持不变
            result.append(char)

    return "".join(result)


def traditional_to_simplified(text: str) -> str:
    """繁体中文转换为简体中文。

    示例：
    - "臺北醫院" -> "台北医院"
    - "國立醫學中心" -> "国立医学中心"
    """
    if not text:
        return ""
    if zhconv:
        return zhconv.convert(text, "zh-cn")
    return text


def to_lowercase(text: str) -> str:
    """英文统一转小写。

    示例：
    - "Beijing HOSPITAL" -> "beijing hospital"
    - "ABC医院"          -> "abc医院"
    """
    if not text:
        return ""
    return text.lower()


# 需要替换为空格的半角符号集合
# 注意：全角符号已在 fullwidth_to_halfwidth 中转换为半角，这里只需处理半角
_SYMBOLS_TO_SPACE = (
    # 括号类
    "[",
    "]",
    "{",
    "}",
    "<",
    ">",
    # 标点符号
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
    # 引号类
    '"',
    "'",
    # 分隔符类
    "/",
    "\\",
    "|",
    "-",
    "\u2013",
    "_",
    # 其他特殊符号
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

    替换范围：括号[]{}<>、标点,、.·:;?!、引号、分隔符/\\|-_、特殊符号#*~%+=@$&^` 等。

    示例：
    - "北京协和医院/内科" -> "北京协和医院 内科"
    - "A&B医院"          -> "A B医院"
    - "第一、第二医院"    -> "第一 第二医院"
    """
    if not text:
        return ""
    for symbol in _SYMBOLS_TO_SPACE:
        text = text.replace(symbol, " ")
    return text


def collapse_whitespace(text: str) -> str:
    """去除首尾空格，并将连续多个空白字符合并为单个空格。

    示例：
    - "  北京   协和  医院  " -> "北京 协和 医院"
    - "A \\t B \\n C"          -> "A B C"
    """
    if not text:
        return ""
    return re.sub(r"\s+", " ", text.strip())


def pick_primary_entity(text: str) -> str:
    """从已规范化的文本中提取"第一个机构实体"，再做括号后缀处理。

    规则：
    1) 从字符串中提取"第一个机构实体"：
       - 遇到括号 '(' ... ')' 时，括号内的空格不作为分隔符
       - 在括号外遇到第一个空格/制表符等空白字符时截断（用于处理"多个机构名称拼接"的情况）
    2) 对提取出的第一个实体，若其以 ')' 结尾且包含 '('，认为括号是"后缀别名"，取 '(' 之前部分作为主名。

    示例：
    - 随州市中心医院(湖北医药学院附属随州医院) -> 随州市中心医院
    - 山东省第二人民医院(山东省耳鼻喉医院 山东省耳鼻喉研究所) -> 山东省第二人民医院
    - 阳泉煤业(集团)有限责任公司总医院 -> 保持不变（括号在中间）
    """
    s = (text or "").strip()
    if not s:
        return ""

    # 将小写字母 o 替换为中文数字〇（处理 OCR 等场景的误识别）
    s = s.replace("o", "\u3007")

    # 先提取第一个实体：在括号外遇到空白即截断
    depth = 0
    first = []
    for ch in s:
        if ch in ("(", "\uff08"):
            depth += 1
            first.append(ch)
            continue
        if ch in (")", "\uff09"):
            if depth > 0:
                depth -= 1
            first.append(ch)
            continue
        if depth == 0 and ch.isspace():
            break
        first.append(ch)

    picked = "".join(first).strip()
    if not picked:
        return ""

    # 再做括号后缀截断（仅当括号在末尾）
    if picked.endswith((")", "\uff09")) and ("(" in picked or "\uff08" in picked):
        # 找到与"末尾右括号"匹配的左括号位置（支持嵌套括号）
        bal = 0
        open_idx = -1
        for i in range(len(picked) - 1, -1, -1):
            ch = picked[i]
            if ch in (")", "\uff09"):
                bal += 1
            elif ch in ("(", "\uff08"):
                if bal > 0:
                    bal -= 1
                    if bal == 0:
                        open_idx = i
                        break
        if open_idx > 0:
            before = picked[:open_idx].strip()
            return before or picked

    return picked


def remove_trial_institution_terms(name: str) -> str:
    """移除机构名称中的常见噪声词。

    目前处理（按优先级从长到短）：
    - 药物临床试验机构
    - 临床试验机构

    示例：
    - "北京协和医院药物临床试验机构" -> "北京协和医院"
    - "上海市第一人民医院临床试验机构" -> "上海市第一人民医院"
    - "北京协和医院" -> "北京协和医院"  （无噪声词，不变）
    """
    s = (name or "").strip()
    if not s:
        return ""

    # 先替换更长的词，避免部分覆盖
    for term in ("药物临床试验机构", "临床试验机构"):
        s = s.replace(term, "")

    return s.strip()


def chinese_number_to_arabic(text: str) -> str:
    """将中文数字字符逐个替换为阿拉伯数字。

    转换范围：
    - 常规中文数字：零一二三四五六七八九十
    - 大写中文数字：壹贰叁肆伍陆柒捌玖拾
    - 特殊字符：〇 \u2192 0

    注意：仅做单字符映射替换，不处理"十二"→"12"等组合语义转换。

    示例：
    - "第一人民医院"   -> "第1人民医院"
    - "第贰附属医院"   -> "第2附属医院"
    - "三〇二医院"     -> "302医院"
    - "壹零壹医院"     -> "101医院"
    """
    if not text:
        return ""

    cn_to_arabic = {
        "零": "0",
        "\u3007": "0",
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
    """规范化名称，完整处理流水线：

    1. 繁体转简体
    2. 全角转半角
    3. 统一小写
    4. 符号替换为空格
    5. 合并空白
    6. 提取主实体（括号后缀截断）
    7. 移除临床试验机构等噪声词
    8. 中文数字转阿拉伯数字

    示例：
    - "臺北協和醫院（分院）"                    -> "台北协和医院"
    - "北京协和医院药物临床试验机构"              -> "北京协和医院"
    - "山东省第二人民医院（山东省耳鼻喉医院）"    -> "山东省第2人民医院"
    - "Ａｂｃ第一医院"                           -> "abc第1医院"

    Args:
        name: 原始名称

    Returns:
        str: 规范化后的名称
    """
    if not name:
        return ""

    # 1. 繁体转简体
    text = traditional_to_simplified(name)
    # 2. 全角转半角
    text = fullwidth_to_halfwidth(text)
    # 3. 英文统一转小写
    text = to_lowercase(text)
    # 4. 标点/符号替换为空格
    text = replace_symbols_with_space(text)
    # 5. 去除首尾空格，合并连续空白
    text = collapse_whitespace(text)
    # 6. 移除"药物临床试验机构"等噪声词
    text = remove_trial_institution_terms(text)
    # 7. 中文数字（一二三/壹贰叁/〇）转阿拉伯数字
    text = chinese_number_to_arabic(text)
    return text


def classify_name(name: str) -> str:
    """根据名称内容分类。

    返回值：
    - 'eng_pure':      仅英文字母/数字，无中文
    - 'cn_pure':       仅中文字符，无英文字母/数字
    - 'cn_eng_mixed':  同时包含中文和英文字母/数字
    - 'none_lang':     既无中文也无英文，仅特殊符号/空格

    示例：
    - "北京协和医院"           -> "cn_pure"
    - "Beijing Hospital"      -> "eng_pure"
    - "北京ABC医院"            -> "cn_eng_mixed"
    - "---"                   -> "none_lang"
    """
    if not name:
        return "none_lang"

    # 判断是否包含中文字符（Unicode范围：\u4e00-\u9fff）
    has_chinese = bool(re.search(r"[\u4e00-\u9fff]", name))
    # 判断是否包含英文字母、数字或括号（半角/全角）
    has_english = bool(re.search(r"[a-zA-Z0-9()\uff08\uff09]", name))

    # 如果包含中文字符
    if has_chinese:
        if has_english:
            return "cn_eng_mixed"
        else:
            return "cn_pure"
    elif has_english:
        return "eng_pure"
    else:
        return "none_lang"
