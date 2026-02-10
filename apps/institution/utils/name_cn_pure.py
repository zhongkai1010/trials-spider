"""CN_PURE 名称清洗辅助函数。

提供纯中文机构名称的清洗逻辑，供 workers/5_cn_pure_cleansing/task.py 调用。
"""

from typing import List

# 默认分隔符列表
DEFAULT_SEPARATORS: List[str] = [" ", "医院", "中心", "学院", "醫院"]


def fix_missing_medical_char_before_yuan(text: str) -> str:
    """缺字修复：文本不含"学院"但含"院"时，在"院"前补"医"。

    规则：
    - 当文本包含"学院"时不处理（如"医学院""护理学院"）
    - 当文本已包含"医"时不处理（说明不是缺字）
    - 当文本中完全不包含"医"，但出现"院"时，将"院"补成"医院"

    示例：
    - "北京协和院"       -> "北京协和医院"    （缺"医"，补上）
    - "上海交通大学附属院" -> "上海交通大学附属医院"
    - "北京协和医院"     -> "北京协和医院"    （已有"医"，不处理）
    - "北京大学医学院"   -> "北京大学医学院"  （含"学院"，不处理）
    - "护理学院"         -> "护理学院"        （含"学院"，不处理）
    """
    if not text:
        return ""
    if "学院" in text:
        return text
    if "院" not in text:
        return text
    if "医" in text:
        return text
    return text.replace("院", "医院")


def process_clean_name_by_separators(
    clean_name: str,
    separators: List[str],
) -> str:
    """按分隔符处理 clean_name：依次分割取首段并保留分隔符。

    处理规则：
    1. 若名称含"号"，按"号"分割取第2段（去除门牌号前缀，如"XX路100号XX医院"）
    2. 按 separators 顺序依次分割，取首段 + 分隔符（保留分隔符本身）
    3. 特殊互斥：同时含"医院"和"中心"时不按"中心"分割；同时含"医院"和"学院"时不按"学院"分割
    4. 若"医院"后紧跟")"，一并保留（如"XX医院)"）
    5. 最后去除所有空格

    示例（使用默认分隔符 [" ", "医院", "中心", "学院", "醫院"]）：
    - "北京协和医院内科门诊"     -> "北京协和医院"     （按"医院"分割取首段+分隔符）
    - "上海市第一人民医院)分院"   -> "上海市第一人民医院)" （"医院"后紧跟")"，一并保留）
    - "XX路100号北京协和医院"    -> "北京协和医院"     （先按"号"取第2段，再按"医院"分割）
    - "北京大学医学中心研究所"   -> "北京大学医学中心"  （按"中心"分割）
    - "北京协和医院 康复中心"    -> "北京协和医院"     （含"医院"时不按"中心"分割，按空格分割）
    """
    new_clean_name = clean_name or ""

    # 如果文字中间有"号"，就按"号"进行分割，取第2个元素
    if new_clean_name and "号" in new_clean_name:
        parts = new_clean_name.split("号")
        if len(parts) >= 2:
            second_part = (parts[1] or "").strip()
            if second_part:
                new_clean_name = second_part

    # 遍历分隔符数组，依次分割取第一个，并保留分隔符
    for separator in separators:
        if not new_clean_name or separator not in new_clean_name:
            continue
        # 特殊情况：如果"医院"和"中心"同时存在，就不按"中心"分割
        if separator == "中心" and "医院" in new_clean_name:
            continue
        # 特殊情况：如果"医院"和"学院"同时存在，就不按"学院"分割
        if separator == "学院" and "医院" in new_clean_name:
            continue

        parts = new_clean_name.split(separator, 1)
        new_clean_name = parts[0] + separator

        # 特殊处理：如果分隔符是"医院"且后面紧跟着")"，则一起保留
        if separator == "医院" and len(parts) > 1:
            remaining = parts[1] or ""
            if remaining.startswith(")"):
                new_clean_name += ")"

    # 最后处理：去除名称中的所有空格
    if new_clean_name:
        new_clean_name = new_clean_name.replace(" ", "")

    return new_clean_name
