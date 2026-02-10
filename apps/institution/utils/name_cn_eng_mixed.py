"""中英混合名称清洗辅助函数。"""

from __future__ import annotations


def strip_lone_i_suffix(text: str) -> str:
    """若字符串中唯一的小写字母是单个 'i'，则按 'i' 分割并取其前面部分。

    规则：
    - 统计字符串中所有小写字母 (a-z)
    - 如果恰好只有一个小写字母且该字母是 'i'，则在 'i' 处截断，取前半段并去除尾部空白
    - 其他情况原样返回

    示例：
    - "北京协和医院PUMCH院区i"         -> "北京协和医院PUMCH院区"
    - "上海交通大学附属瑞金医院RJ i 内科" -> "上海交通大学附属瑞金医院RJ "  (取 'i' 前面部分)
    - "Beijing Hospital"               -> "Beijing Hospital"  (含多个小写字母，不处理)
    - "北京协和医院ABC"                 -> "北京协和医院ABC"   (无小写字母，不处理)
    - "北京协和医院a"                   -> "北京协和医院a"     (小写字母不是 'i'，不处理)

    Args:
        text: 输入字符串

    Returns:
        str: 处理后的字符串
    """
    if not text:
        return ""

    lower_chars = [ch for ch in text if ch.islower()]
    if len(lower_chars) == 1 and lower_chars[0] == "i":
        idx = text.index("i")
        return text[:idx].rstrip()

    return text


def replace_lone_o_with_zero(text: str) -> str:
    """若字符串中唯一的小写字母是单个 'o'，则将 'o' 替换为中文数字 '〇'。

    规则：
    - 统计字符串中所有小写字母 (a-z)
    - 如果恰好只有一个小写字母且该字母是 'o'，则将其替换为 '〇'
    - 其他情况原样返回

    示例：
    - "山东省第二〇五医院o" -> "山东省第二〇五医院〇"  (唯一小写字母是 'o'，替换)
    - "北京三o一医院"       -> "北京三〇一医院"        (唯一小写字母是 'o'，替换)
    - "Beijing Hospital"   -> "Beijing Hospital"    (含多个小写字母，不处理)
    - "北京协和医院ABC"     -> "北京协和医院ABC"       (无小写字母，不处理)

    Args:
        text: 输入字符串

    Returns:
        str: 处理后的字符串
    """
    if not text:
        return ""

    lower_chars = [ch for ch in text if ch.islower()]
    if len(lower_chars) == 1 and lower_chars[0] == "o":
        return text.replace("o", "\u3007")

    return text


def truncate_after_hospital(text: str) -> str:
    """若字符串包含"医院"且不含"中心"，则在第一个"医院"处截断，保留"医院"及其前面的内容。

    规则：
    - 如果字符串包含"中心"，不做截断处理（如"医院中心""中心医院"等场景）
    - 如果字符串中包含"医院"且不含"中心"，取第一个"医院"及其前面部分
    - 如果不包含"医院"，原样返回

    示例：
    - "北京协和医院PUMCH院区"             -> "北京协和医院"
    - "上海瑞金医院RJH内科门诊部"         -> "上海瑞金医院"
    - "中山大学附属第一医院east wing"     -> "中山大学附属第一医院"
    - "北京大学第三医院第二医院"           -> "北京大学第三医院"  (取第一个"医院")
    - "上海医院管理中心ABC"               -> "上海医院管理中心ABC"  (含"中心"，不处理)
    - "北京肿瘤医院防治中心east"          -> "北京肿瘤医院防治中心east"  (含"中心"，不处理)
    - "Beijing Hospital"                 -> "Beijing Hospital"  (无"医院"，不处理)

    Args:
        text: 输入字符串

    Returns:
        str: 处理后的字符串
    """
    if not text:
        return ""

    if "中心" in text:
        return text

    keyword = "医院"
    idx = text.find(keyword)
    if idx >= 0:
        return text[: idx + len(keyword)]

    return text


def extract_after_hao(text: str) -> str:
    """若字符串包含"号"，则取"号"后面的内容；若后面为空则返回原字符串。

    规则：
    - 如果字符串中包含"号"，取第一个"号"后面的部分并去除首尾空白
    - 如果"号"后面的内容为空（即"号"在末尾），返回原字符串
    - 如果不包含"号"，原样返回

    示例：
    - "北京市海淀区花园路7号北京协和医院" -> "北京协和医院"
    - "上海市浦东新区100号瑞金医院门诊"   -> "瑞金医院门诊"
    - "北京市朝阳区10号"                  -> "北京市朝阳区10号"  ("号"在末尾，返回原字符串)
    - "北京协和医院"                       -> "北京协和医院"      (无"号"，不处理)

    Args:
        text: 输入字符串

    Returns:
        str: 处理后的字符串
    """
    if not text:
        return ""

    idx = text.find("号")
    if idx >= 0:
        after = text[idx + 1 :].strip()
        if after:
            return after

    return text


def clean_cn_eng_mixed_name(text: str) -> str:
    """中英混合名称清洗统一入口，依次执行全部清洗步骤。

    处理流水线：
    1. strip_lone_i_suffix  — 去除孤立的小写 i 后缀
    2. replace_lone_o_with_zero — 孤立的小写 o 替换为〇
    3. extract_after_hao — 按"号"提取后半段地址信息
    4. truncate_after_hospital — 按"医院"截断尾部噪声

    示例：
    - "北京市海淀区7号北京协和医院PUMCH院区" -> "北京协和医院"
    - "山东省第二〇五医院o"                   -> "山东省第二〇五医院〇"
    - "北京协和医院PUMCH院区i"               -> "北京协和医院"

    Args:
        text: 输入的中英混合名称

    Returns:
        str: 清洗后的名称
    """
    if not text:
        return ""

    # 1. 去除孤立的小写 i 后缀
    result = strip_lone_i_suffix(text)
    # 2. 孤立的小写 o 替换为〇
    result = replace_lone_o_with_zero(result)
    # 3. 按"号"提取后半段
    result = extract_after_hao(result)
    # 4. 按"医院"截断尾部噪声
    result = truncate_after_hospital(result)

    return result
