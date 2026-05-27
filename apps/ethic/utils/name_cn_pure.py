"""纯中文伦理委员会名称清洗辅助函数.

提供纯中文伦理委员会名称的规则化清洗逻辑, 供 4_cn_pure_cleansing worker 调用.
"""

from __future__ import annotations


def truncate_before_hospital(text: str) -> str:
    """若文本中包含"医院"，则按"医院"分隔取前半部分，并保留"医院"本身。

    规则:
    - 查找子串 "医院"
    - 若找到, 在该子串起始位置截断, 返回其前面的内容 + "医院", 并去除尾部空白
    - 若未找到, 则原样返回

    示例:
    - "北京协和医院伦理委员会" -> "北京协和医院"
    - "上海中山医院" -> "上海中山医院"
    """
    if not text:
        return ""

    keyword = "医院"
    idx = text.find(keyword)
    if idx == -1:
        return text

    return (text[: idx + len(keyword)]).rstrip()


def remove_all_spaces(text: str) -> str:
    """去除字符串中所有空白字符（空格、制表符等）。"""
    if not text:
        return ""

    return "".join(text.split())


def strip_ethic_suffix(text: str) -> str:
    """将伦理委员会相关后缀替换为空格（按长度降序替换，避免部分匹配）。"""
    if not text:
        return ""

    # 按长度降序排列，长的先替换，避免部分匹配
    suffixes = [
        "药物临床试验药物临床试验临床科研及新技术临床科研",
        "医学伦理委员会科研与医疗新技术新项目伦理组",
        "科研伦理委员学术委员会伦理道德专门委员会",
        "医学伦理委员会疫苗临床研究分会",
        "营养与食品安全所伦理评审委员会",
        "伦理委员会药物临床研究审批件",
        "临床试验与生物医学伦理专委会",
        "生物医学研究伦理审查分委员会",
        "疫苗临床研究伦理审查委员会",
        "伦理管理委员会伦理学委员会",
        "伦理及人体和动物保护委员会",
        "生物医学伦理委员会办公室",
        "科技伦理委员会医学委员会",
        "生物医学科研伦理分委员会",
        "疫苗临床试验疫苗临床试验",
        "人体实验伦理管理委员会",
        "科学研究伦理审查委员会",
        "临床药理基地儿科专业组",
        "学研究伦理审查委员会",
        "药物临床试验伦理委员",
        "临床试验伦理专委会",
        "医学伦理专家委员会",
        "伦理道德专门委员会",
        "伦理与道德委员会",
        "伦理管理委员会",
        "医学伦理委员会",
        "伦理审查委员会",
        "伦理道德委员会",
        "医学伦理委员",
        "伦理审查意见",
        "伦理审查批件",
        "疫苗临床试验",
        "药物临床试验",
        "伦理审查会",
        "伦理委员会",
        "伦理专委会",
        "药物临床",
        "伦理会",
    ]

    result = text
    for suffix in suffixes:
        result = result.replace(suffix, " ")
    return result


def clean_cn_pure_name(text: str | None) -> str:
    """纯中文伦理委员会名称清洗统一入口.

    Args:
        text: 待清洗的原始名称（可能为 None 或空字符串）。

    Returns:
        清洗后的名称字符串；若输入为空则返回空字符串。
    """
    if not text:
        return ""

    # 去除所有空白字符
    result = remove_all_spaces(text.strip())
    # 含"医院" → 截取"医院"及之前的内容
    result = truncate_before_hospital(result)
    # 去除伦理委员会相关后缀
    result = strip_ethic_suffix(result)

    return result.strip()
