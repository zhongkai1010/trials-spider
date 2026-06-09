"""CN_PURE 名称清洗辅助函数.

提供纯中文机构名称的清洗逻辑, 供 workers/5_cn_pure_cleansing/task.py 调用.
"""

from __future__ import annotations


def remove_all_spaces(text: str) -> str:
    """移除文本中的所有空格字符。

    说明:
    - 包含普通空格和其他空白字符（如制表符、换行等），统一删除
    - 该步骤应在其他清洗规则之前执行, 确保后续逻辑不受空格影响

    示例:
    - " 北京 协和 医院 " -> "北京协和医院"
    - "北京\t协和\n医院" -> "北京协和医院"
    """
    if not text:
        return ""
    return "".join(ch for ch in text if not ch.isspace())


def normalize_special_symbols(text: str) -> str:
    """规范化特殊符号：仅将“○”替换为“〇”。

    背景:
    - 数据中有时会混用 “○”(white circle, U+25CB) 与 “〇”(ideographic number zero, U+3007) 表示中文数字 0。
    - 其他括号、逗号、冒号、分号等符号的处理交给后续清洗步骤或上游流程。

    示例:
    - "二○二医院(本部)" -> "二〇二医院(本部)"
    - "(○)" -> "(〇)"

    Args:
        text: 输入字符串

    Returns:
        str: 规范化后的字符串
    """
    if not text:
        return ""

    return text.replace("○", "\u3007")


def truncate_before_clinical_trial_center(text: str) -> str:
    """若文本包含临床试验/研究功能性尾缀，则在该关键词处截断并取前缀。

    说明：
    - 该规则用于去除机构名称尾部的功能性后缀（例如“XX医院药物临床试验机构”）。
    - 需要按长词优先匹配，否则会被子串提前截断，导致残留“国家药物”等前缀。

    示例：
    - "北京协和医院药物临床试验中心" -> "北京协和医院"
    - "北京协和医院临床试验中心" -> "北京协和医院"
    - "北京协和医院国家药物临床试验机构" -> "北京协和医院"
    - "北京协和医院国家药物临床研究机构" -> "北京协和医院"
    - "药物临床试验中心" -> ""  (关键词在开头时取前缀为空)

    Args:
        text: 输入字符串

    Returns:
        str: 截断后的字符串
    """
    if not text:
        return ""

    # 长词优先，避免子串提前命中后残留“国家药物”等前缀
    for keyword in (
        "国家药物临床试验机构",
        "国家药物临床研究机构",
        "药物临床试验机构",
        "药物临床研究机构",
        "国家临床试验机构",
        "国家临床研究机构",
        "临床试验机构",
        "临床研究机构",
        "药物临床试验中心",
        "药物临床研究中心",
        "临床试验中心",
        "临床研究中心",
    ):
        idx = text.find(keyword)
        if idx >= 0:
            return text[:idx]

    return text


def apply_separator_center(text: str) -> str:
    """按最后一次出现的「中心」分割, 只保留分隔符及其之前部分.

    与 `apply_separator_hospital` 类似: 用于去掉「中心」之后的科室/院区等尾缀.
    含半角或全角左括号时本步不处理, 交由括号相关步骤统一处理.
    若最后一次「中心」之后的文本是医院主体的一部分（如「中心人民医院」、
    「中心医院分院」、「中心中央医院」）, 视为机构名整体, 本步不裁剪.

    示例:
    - "北京大学医学中心医院分院" -> "北京大学医学中心医院分院" (「中心」后紧跟「医院」, 本步不处理)
    - "四平市中心人民医院" -> "四平市中心人民医院" (「中心」后为人民医院, 本步不处理)
    - "国立癌症研究中心中央医院" -> "国立癌症研究中心中央医院" (「中心」后为中央医院, 本步不处理)
    - "某某医疗中心门诊部" -> "某某医疗中心"
    - "三亚中心医院(海南省第三人民医院)" -> 原样返回 (含括号不在此步处理)
    - "北京协和医院" -> "北京协和医院" (不含「中心」时保持不变)

    Args:
        text: 输入字符串.

    Returns:
        str: 截断后的字符串.
    """
    if not text or "中心" not in text:
        return text
    if "(" in text or "（" in text:
        return text
    parts = text.rsplit("中心", 1)
    if len(parts) == 2 and (
        parts[1].startswith("医院")
        or parts[1].startswith("人民医院")
        or parts[1].startswith("中央医院")
        or parts[1].startswith("附属医院")
    ):
        return text
    return parts[0] + "中心"


def apply_separator_hospital(text: str) -> str:
    """按“医院”分割取首段 + 分隔符, 并处理紧跟的右括号.

    特殊规则:
    - 若文本中含“中心”, 本步不处理（避免与“中心”类机构名冲突）.

    示例:
    - "上海市第一人民医院分院" -> "上海市第一人民医院"
    - "北京大学医学中心医院分院" -> "北京大学医学中心医院分院" (因含“中心”本步不处理)
    - "蚌埠医学院第一附属医院(蚌埠医学院附属肿瘤医院)" -> 原样返回 (因含括号不在此步处理)
    - "协和门诊部" -> "协和门诊部" (不含“医院”时保持不变)
    """
    if not text or "医院" not in text:
        return text
    if "中心" in text:
        return text
    # 含括号的情况交由后续括号截断步骤处理, 本步直接跳过
    if "(" in text or "（" in text:
        return text
    parts = text.rsplit("医院", 1)
    return parts[0] + "医院"


def remove_repeated_hospital_suffix(text: str) -> str:
    """去掉“完整医院名 + 短医院名”形式的重复医院尾缀。

    规则：
    - 仅处理文本中出现 2 个及以上“医院”的情况。
    - 若最后一个“医院”之前的短名片段已经出现在前半段，则认为是重复尾缀并删除。
    - 不处理“医院医院”以外的复杂别名合并，避免误伤合法复合机构名。

    示例：
    - "华中科技大学同济医学院附属协和医院协和医院" -> "华中科技大学同济医学院附属协和医院"
    - "北京大学第一医院第一医院" -> "北京大学第一医院"
    - "中国人民解放军第四军医大学第一附属医院消化病医院" -> 原样返回

    Args:
        text: 输入字符串

    Returns:
        str: 去重后的字符串
    """
    if not text or text.count("医院") < 2:
        return text

    last_idx = text.rfind("医院")
    prev_idx = text.rfind("医院", 0, last_idx)
    if prev_idx < 0:
        return text

    prefix = text[: prev_idx + len("医院")]
    repeated_name = text[prev_idx + len("医院") : last_idx + len("医院")]
    if repeated_name and repeated_name in prefix:
        return prefix
    return text


def truncate_at_first_parenthesis(text: str) -> str:
    """若文本中包含左括号, 根据括号内文本长度决定是否在该处截断。

    规则:
    - 同时支持半角/全角左括号: "("、"（"
    - 查找第一个左括号位置及其后对应的右括号:
      - 若不存在左括号, 原样返回
      - 若存在左括号, 提取括号内文本:
        - 若括号内文本长度 < 3 个字符, 视为短地名/简称, 不截断, 原样返回
        - 若括号内文本长度 >= 3 个字符, 在左括号处截断, 只保留括号前部分

    示例:
    - "三亚中心医院(海南省第三人民医院)" -> "三亚中心医院"
    - "蚌埠医学院第一附属医院(蚌埠医学院附属肿瘤医院)" -> "蚌埠医学院第一附属医院"
    - "河南(郑州)中汇心血管病医院" -> "河南(郑州)中汇心血管病医院"  (括号内为“郑州”, 长度 2, 不截断)
    """
    if not text:
        return ""

    # 先找半角括号, 再找全角括号, 取最靠前的一个
    idx_paren = text.find("(")
    idx_full_paren = text.find("（")
    if idx_paren == -1 or (idx_full_paren != -1 and idx_full_paren < idx_paren):
        idx_paren = idx_full_paren

    if idx_paren == -1:
        return text

    # 查找对应的右括号, 用于判断括号内文本长度
    idx_close = text.find(")", idx_paren + 1)
    idx_full_close = text.find("）", idx_paren + 1)
    if idx_close == -1 or (idx_full_close != -1 and idx_full_close < idx_close):
        idx_close = idx_full_close

    # 若能找到右括号, 根据括号内文本长度决定是否截断
    if idx_close != -1:
        inner = text[idx_paren + 1 : idx_close]
        if len(inner) < 3:
            return text

    return text[:idx_paren]


def clean_cn_pure_name(clean_name: str) -> str:
    """CN_PURE clean_name 清洗统一入口.

    说明:
    - 本函数作为纯中文机构名称清洗的统一出口, 供 worker 直接调用.
    - 内部主要执行以下步骤（按顺序）:
      1. 去掉所有空白字符
      2. “○” 规范为 “〇”
      3. 针对临床试验/研究中心或机构尾缀做截断
      4. 按最后一次“中心”截断尾部科室/院区等（含括号时本步跳过）
      5. 按“医院”截断尾部科室/附属信息（含「中心」或括号时本步跳过）
      6. 根据括号内文本长度决定是否按第一个括号截断
      7. 再次按“医院”截断, 清理括号处理后可能残留的尾缀（含「中心」时本步同样跳过）
      8. 去掉“完整医院名 + 短医院名”形式的重复医院尾缀
    - 若以上步骤得到空字符串（或仅空白）, 则退回为入参 `clean_name` 原文, 避免丢名.

    示例:
    - "XX路100号北京协和医院内科门诊" -> "北京协和医院"
    - "北京协和医院药物临床试验中心" -> "北京协和医院"

    Args:
        clean_name: 待清洗名称, 通常为数据库中的 clean_name 字段.

    Returns:
        str: 清洗后的名称；若清洗结果为空则返回入参原文.
    """
    if not clean_name:
        return ""

    # 1. 先移除所有空格字符
    result = remove_all_spaces(clean_name)
    # 2. 规范化特殊符号：仅将“○”替换为“〇”
    result = normalize_special_symbols(result)
    # 3. 临床试验中心截断
    result = truncate_before_clinical_trial_center(result)
    # 4. 按最后一次“中心”分割取前段 + “中心”
    result = apply_separator_center(result)
    # 5. 按“医院”分割取首段 + 分隔符（含「中心」或括号时本步跳过）
    result = apply_separator_hospital(result)
    # 6. 若存在括号, 在第一个括号处（视括号内文本长度）截断为括号前部分
    result = truncate_at_first_parenthesis(result)
    # 7. 再次按“医院”分割取首段, 去掉括号处理后可能残留的尾缀（含「中心」时本步跳过）
    result = apply_separator_hospital(result)
    # 8. 去掉“完整医院名 + 短医院名”形式的重复医院尾缀
    result = remove_repeated_hospital_suffix(result)
    if not (result or "").strip():
        return clean_name
    return result
