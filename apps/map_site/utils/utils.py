"""
名称处理工具模块

提供机构名称的规范化、分类等非数据库操作功能。
"""

import re
import zhconv  # type: ignore
from typing import Dict, List


def _fullwidth_to_halfwidth(text: str) -> str:
    """将全角字符转换为半角字符

    Args:
        text: 包含全角字符的文本

    Returns:
        str: 转换后的文本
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


def normalize_name(name: str) -> str:
    """规范化名称：繁体转简体、全角转半角、去除空格、统一大小写、替换符号为空格

    Args:
        name: 原始名称

    Returns:
        str: 规范化后的名称
    """
    if not name:
        return ""

    # 繁体转简体
    if zhconv:
        normalized = zhconv.convert(name, "zh-cn")
    else:
        normalized = name

    # 全角转半角
    normalized = _fullwidth_to_halfwidth(normalized)

    # 统一大小写：英文全部转小写
    normalized = normalized.lower()

    # 半角符号替换为空格
    # 注意：全角符号已在全角转半角步骤中转换为半角，这里只需要处理半角符号
    # 包括：括号、标点、分隔符、特殊字符等
    symbols_to_replace = [
        # 括号类
        "[",
        "]",  # 方括号
        "{",
        "}",  # 花括号
        "<",
        ">",  # 尖括号
        # 标点符号
        ",",  # 逗号
        "、",  # 中文顿号（保留，因为顿号不是全角标点）
        ".",  # 句号
        "·",  # 中间点
        "•",  # 项目符号
        "…",  # 省略号
        ":",  # 冒号
        ";",  # 分号
        "?",  # 问号
        "!",  # 感叹号
        # 引号类
        '"',  # 双引号
        "'",  # 单引号
        # 分隔符类
        "/",  # 斜杠
        "\\",  # 反斜杠
        "|",  # 竖线
        "-",  # 连字符
        "–",  # 半角破折号
        "_",  # 下划线
        # 其他特殊符号
        "#",  # 井号
        "*",  # 星号
        "~",  # 波浪号
        "%",  # 百分号
        "+",  # 加号
        "=",  # 等号
        "@",  # @符号
        "$",  # 美元符号
        "&",  # &符号
        "^",  # 脱字符
        "`",  # 反引号
    ]

    # 逐个替换符号为空格
    for symbol in symbols_to_replace:
        normalized = normalized.replace(symbol, " ")

    # 去除首尾空格
    normalized = normalized.strip()

    # 删除中间多余空格：多个连续空格合并为一个空格
    normalized = re.sub(r"\s+", " ", normalized)

    return normalized


def classify_name(name: str) -> str:
    """根据名称内容分类

    Args:
        name: 机构名称

    Returns:
        str: 分类类型，可选值：
            - 'eng_pure': 仅包含英文字母、数字、英文标点，无任何中文字符
            - 'cn_pure': 仅包含简体中文字符、中文标点，无任何英文字母和数字
            - 'traditional': 包含繁体中文字符，无任何英文字母和数字
            - 'cn_eng_mixed': 同时包含中文字符和英文字母/数字
            - 'none_lang': 既无中文字符，也无英文字母和数字，仅包含特殊符号、空格等
    """
    if not name:
        return "none_lang"

    # 判断是否包含中文字符（Unicode范围：\u4e00-\u9fff）
    has_chinese = bool(re.search(r"[\u4e00-\u9fff]", name))
    # 判断是否包含英文字母或数字
    has_english = bool(re.search(r"[a-zA-Z0-9]", name))

    # 如果包含中文字符，检查是否包含繁体
    if has_chinese:
        # 使用 zhconv 检测繁体：如果转换为简体后发生变化，说明包含繁体
        try:
            simplified = zhconv.convert(name, "zh-cn")
            has_traditional = simplified != name
        except Exception:
            # 如果转换失败，默认不包含繁体
            has_traditional = False

        if has_english:
            return "cn_eng_mixed"
        elif has_traditional:
            return "traditional"
        else:
            return "cn_pure"
    elif has_english:
        return "eng_pure"
    else:
        return "none_lang"


def merge_name_records(
    cfdi_records: List[Dict[str, str]],
    ctr_records: List[Dict[str, str]],
    cde_records: List[Dict[str, str]],
) -> List[Dict[str, str]]:
    """合并三个来源的机构名称记录

    Args:
        cfdi_records: CFDI来源的记录列表
        ctr_records: CTR来源的记录列表
        cde_records: CDE来源的记录列表

    Returns:
        List[Dict[str, str]]: 合并后的记录列表
    """
    merged = []
    merged.extend(cfdi_records)
    merged.extend(ctr_records)
    merged.extend(cde_records)
    return merged
