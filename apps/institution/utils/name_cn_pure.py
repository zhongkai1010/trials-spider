"""CN_PURE 名称清洗辅助函数.

提供纯中文机构名称的清洗逻辑, 供 workers/5_cn_pure_cleansing/task.py 调用.
"""

from __future__ import annotations


def normalize_special_symbols(text: str) -> str:
    """规范化特殊符号：将“○”替换为“〇”，并移除括号和逗号/冒号/分号。

    背景:
    - 数据中有时会混用 “○”(white circle, U+25CB) 与 “〇”(ideographic number zero, U+3007) 表示中文数字 0。
    - 名称中常出现无实际含义的括号、逗号、冒号、分号等符号，影响后续匹配与去重。

    示例:
    - "二○二医院(本部)" -> "二〇二医院本部"
    - "(○)" -> "〇"
    - "北京协和医院, 门诊部" -> "北京协和医院 门诊部"

    Args:
        text: 输入字符串

    Returns:
        str: 规范化后的字符串
    """
    if not text:
        return ""

    normalized = text.replace("○", "\u3007")
    # 移除半角/全角括号本身, 保留括号中的文字
    normalized = (
        normalized.replace("(", "")
        .replace(")", "")
        .replace("（", "")
        .replace("）", "")
    )
    # 去掉常见无语义分隔符: 逗号/冒号/分号(含中英文符号)
    normalized = (
        normalized.replace(",", "")
        .replace("，", "")
        .replace(":", "")
        .replace("：", "")
        .replace(";", "")
        .replace("；", "")
    )
    return normalized


def truncate_before_clinical_trial_center(text: str) -> str:
    """若文本包含“药物临床试验中心”或“临床试验中心”，则在该关键词处截断并取前缀。

    说明：
    - 该规则用于去除机构名称尾部的功能性后缀（例如“XX医院药物临床试验中心”）。
    - 需要优先匹配“药物临床试验中心”，否则会被其子串“临床试验中心”提前截断，导致残留“药物”。

    示例：
    - "北京协和医院药物临床试验中心" -> "北京协和医院"
    - "北京协和医院临床试验中心" -> "北京协和医院"
    - "药物临床试验中心" -> ""  (关键词在开头时取前缀为空)

    Args:
        text: 输入字符串

    Returns:
        str: 截断后的字符串
    """
    if not text:
        return ""

    # 长词优先，避免 "药物临床试验中心" 被 "临床试验中心" 误命中后截断为 "药物"
    for keyword in ("药物临床试验中心", "临床试验中心"):
        idx = text.find(keyword)
        if idx >= 0:
            return text[:idx]

    return text


def apply_separator_space(text: str) -> str:
    """按空格分割取首段 + 分隔符.

    示例:
    - "北京协和医院 内科门诊" -> "北京协和医院 "
    - "北京协和医院" -> "北京协和医院" (无空格时保持不变)
    """
    if not text or " " not in text:
        return text
    parts = text.rsplit(" ", 1)
    return parts[0] + " "


def apply_separator_hospital(text: str) -> str:
    """按“医院”分割取首段 + 分隔符, 并处理紧跟的右括号.

    示例:
    - "上海市第一人民医院分院" -> "上海市第一人民医院"
    - "上海市第一人民医院)分院" -> "上海市第一人民医院)"
    - "协和门诊部" -> "协和门诊部" (不含“医院”时保持不变)
    """
    if not text or "医院" not in text:
        return text
    parts = text.rsplit("医院", 1)
    new_text = parts[0] + "医院"
    if len(parts) > 1:
        remaining = parts[1] or ""
        if remaining.startswith(")"):
            new_text += ")"
    return new_text


def apply_separator_center(text: str) -> str:
    """按“中心”分割取首段 + 分隔符, 含“医院”时跳过.

    示例:
    - "北京大学医学中心研究所" -> "北京大学医学中心"
    - "北京协和医院 康复中心" -> "北京协和医院 康复中心" (因含“医院”不裁剪)
    """
    if not text or "中心" not in text:
        return text
    if "医院" in text:
        return text
    parts = text.rsplit("中心", 1)
    return parts[0] + "中心"


def apply_separator_college(text: str) -> str:
    """按“学院”分割取首段 + 分隔符, 含“医院”时跳过.

    示例:
    - "北京大学医学院附属医院" -> "北京大学医学院"
    - "北京协和医院学院路院区" -> "北京协和医院学院路院区" (因含“医院”不裁剪)
    """
    if not text or "学院" not in text:
        return text
    if "医院" in text:
        return text
    parts = text.rsplit("学院", 1)
    return parts[0] + "学院"


def apply_separator_traditional_hospital(text: str) -> str:
    """按“醫院”分割取首段 + 分隔符.

    示例:
    - "臺北榮民總醫院內科" -> "臺北榮民總醫院"
    """
    if not text or "醫院" not in text:
        return text
    parts = text.rsplit("醫院", 1)
    return parts[0] + "醫院"


def clean_cn_pure_name(clean_name: str) -> str:
    """CN_PURE clean_name 清洗统一入口.

    说明:
    - 本函数作为纯中文机构名称清洗的统一出口, 供 worker 直接调用.
    - 内部执行三步: ○->〇 规范化 -> 临床试验中心截断 -> 按分隔符裁剪.

    示例:
    - "XX路100号北京协和医院内科门诊" -> "北京协和医院"
    - "北京协和医院药物临床试验中心" -> "北京协和医院"

    Args:
        clean_name: 待清洗名称, 通常为数据库中的 clean_name 字段.

    Returns:
        str: 清洗后的名称.
    """
    if not clean_name:
        return ""

    # 1. 特殊符号规范化(○->〇, 去掉括号及逗号/冒号/分号等分隔符)
    result = normalize_special_symbols(clean_name)
    # 2. 临床试验中心截断
    result = truncate_before_clinical_trial_center(result)
    # 3. 按分隔符裁剪
    result = apply_separator_space(result)
    # 4. 按分隔符裁剪
    result = apply_separator_hospital(result)
    # 5. 按分隔符裁剪
    result = apply_separator_center(result)
    # 6. 按分隔符裁剪
    result = apply_separator_college(result)
    # 7. 按分隔符裁剪
    result = apply_separator_traditional_hospital(result)

    # 4. 统一去掉空格
    if result:
        result = result.replace(" ", "")

    return result
