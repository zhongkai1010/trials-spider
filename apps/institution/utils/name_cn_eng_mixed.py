"""中英混合名称清洗辅助函数.

提供中英混合机构名称的规则化清洗逻辑, 供 4_cn_eng_mixed_cleansing worker 调用.
"""

from __future__ import annotations


def strip_lone_i_suffix(text: str) -> str:
    """若字符串中的字母全部是 'i'（不含其他字母），则在第一个 'i' 处截断，取前面部分。

    规则:
    - 统计字符串中所有 ASCII 字母 (a-zA-Z)
    - 如果所有字母都是 'i' 或 'I'（即不含其他字母），则在第一个 'i' 处截断，取前半段并去除尾部空白
    - 如果不含任何字母, 原样返回
    - 如果含有非 i/I 的字母, 原样返回

    示例:
    - "北京协和医院院区i"           -> "北京协和医院院区"
    - "上海瑞金医院 i 内科"         -> "上海瑞金医院"
    - "第二〇五医院ii"              -> "第二〇五医院"
    - "Beijing Hospital"           -> "Beijing Hospital"
    - "北京协和医院"                -> "北京协和医院"
    """
    if not text:
        return ""

    alpha_chars = [ch for ch in text if ch.isalpha() and ch.isascii()]
    if alpha_chars and all(ch in ("i", "I") for ch in alpha_chars):
        idx = text.index("i") if "i" in text else text.index("I")
        return text[:idx].rstrip()

    return text


def replace_lone_o_with_zero(text: str) -> str:
    """若字符串中的字母全部是 'o'（不含其他字母），则将所有 'o' 替换为中文数字 '〇'。

    规则:
    - 统计字符串中所有字母 (a-zA-Z)
    - 如果所有字母都是 'o' 或 'O', 则将 'o' 替换为 '〇'
    - 如果不含任何字母, 原样返回
    - 如果含有非 o/O 的字母, 原样返回

    示例:
    - "山东省第二〇五医院o" -> "山东省第二〇五医院〇"
    - "北京三o一医院"       -> "北京三〇一医院"
    - "第二oo五医院"        -> "第二〇〇五医院"
    - "Beijing Hospital"   -> "Beijing Hospital"
    - "北京协和医院ABC"     -> "北京协和医院ABC"
    - "北京协和医院"        -> "北京协和医院"
    """
    if not text:
        return ""

    alpha_chars = [ch for ch in text if ch.isalpha() and ch.isascii()]
    if alpha_chars and all(ch in ("o", "O") for ch in alpha_chars):
        return text.replace("o", "\u3007")

    return text


def truncate_after_hao(text: str) -> str:
    """若文本中包含“号”，则按“号”分隔取后半部分（去掉地址/门牌号前缀）。

    规则:
    - 查找字符 "号"
    - 若存在, 按第一个 "号" 分隔为两部分:
      - 若后半部分去除首尾空白后为空, 则不做处理, 返回原文本
      - 若后半部分非空, 则返回后半部分（去除首尾空白）
    - 若不存在 "号", 则原样返回

    示例:
    - "北京市海淀区7号北京协和医院"   -> "北京协和医院"
    - "XX路100号 北京协和医院 PUMCH" -> "北京协和医院 PUMCH"
    - "北京协和医院"                 -> "北京协和医院"
    """
    if not text:
        return ""

    if "号" not in text:
        return text

    parts = text.split("号", 1)
    if len(parts) < 2:
        return text

    tail = (parts[1] or "").strip()
    if not tail:
        return text

    return tail


def normalize_parentheses(text: str) -> str:
    """按规则依次规范括号相关的特殊情况。

    处理步骤（顺序执行）:
    1. 如果文本中包含 "((", 视为整体分隔符, 按 "((" 分隔取前半部分
    2. 如果文本中包含 "))", 将所有 "))" 统一替换为单个 ")"
    3. 如果文本中只包含 "("（不包含 ")"）, 按第一个 "(" 分隔取前半部分
    4. 如果文本以 ")" 结尾, 且前文中存在 "(", 按第一个 "(" 分隔取前半部分
    5. 如果文本中只包含 ")"（不包含 "("）, 按第一个 ")" 分隔取前半部分
    """
    if not text:
        return ""

    s = text

    # 步骤1: 按 "((" 分隔取前半部分
    if "((" in s:
        s = s.split("((", 1)[0]

    # 步骤2: 将 "))" 规范为单个 ")"
    if "))" in s:
        s = s.replace("))", ")")

    # 步骤3: 只包含 "("（不含 ")"）时按 "(" 分隔取前半部分
    if "(" in s and ")" not in s:
        s = s.split("(", 1)[0]
        return s.rstrip()

    # 步骤4: 以 ")" 结尾且前文中存在 "(" 时按 "(" 分隔取前半部分
    if s.endswith(")") and "(" in s:
        s = s.split("(", 1)[0]

    # 步骤5: 只包含 ")"（不含 "("）时按 ")" 分隔取前半部分
    if ")" in s and "(" not in s:
        s = s.split(")", 1)[0]

    return s.rstrip()


def truncate_at_gcp(text: str) -> str:
    """若文本中包含“gcp”标记，则在该标记处截断, 保留前半部分。

    规则:
    - 不区分大小写查找子串 "gcp"
    - 若找到, 在子串起始位置截断, 返回其前面的内容并去除尾部空白
    - 若未找到, 则原样返回
    """
    if not text:
        return ""

    lower = text.lower()
    idx = lower.find("gcp")
    if idx == -1:
        return text

    return text[:idx].rstrip()


def truncate_before_hospital(text: str) -> str:
    """若文本中包含“医院”，则按“医院”分隔取前半部分, 并保留“医院”本身。

    规则:
    - 查找子串 "医院"
    - 若找到, 在该子串起始位置截断, 返回其前面的内容 + "医院", 并去除尾部空白
    - 若未找到, 则原样返回
    """
    if not text:
        return ""

    keyword = "医院"
    idx = text.find(keyword)
    if idx == -1:
        return text

    return (text[: idx + len(keyword)]).rstrip()


def normalize_cn_digits(text: str) -> str:
    """按规则规范化文本中的阿拉伯数字。

    规则:
    - 若文本中出现的 ASCII 数字全部为 "0"(可以是多个 0), 且没有其他数字, 则将所有 "0" 替换为中文数字 "〇"
    - 若文本中存在连续数字串, 且长度 >= 5, 则将该数字串逐位替换为中文数字(0->〇, 1->一, ... , 9->九)
    - 若连续数字串长度 >= 1 且其后紧跟 "医院", 也将该数字串逐位替换为中文数字(支持 "3201医院"、"81医院" 等)
    - 若文本中包含 3 个 ASCII 数字, 则将这 3 个数字逐个替换为中文数字
    - 若文本中仅包含 2 个 ASCII 数字, 且文本以这 2 个数字开头, 则去掉开头的 2 个数字
    - 若文本中存在“第”字且其后紧跟阿拉伯数字, 则将这些紧跟在“第”后的阿拉伯数字逐个替换为中文数字
    """
    if not text:
        return ""

    # 统计所有 ASCII 数字, 用于后续规则分支判断
    digits = [ch for ch in text if ch.isascii() and ch.isdigit()]
    digit_count = len(digits)

    # 规则1: 所有数字都是 0, 统一替换为中文 〇
    if digit_count >= 1 and all(d == "0" for d in digits):
        return text.replace("0", "\u3007")

    digit_to_cn = {
        "0": "\u3007",
        "1": "一",
        "2": "二",
        "3": "三",
        "4": "四",
        "5": "五",
        "6": "六",
        "7": "七",
        "8": "八",
        "9": "九",
    }

    # 规则2: 连续数字串长度较长时, 将该数字串逐位替换为中文数字:
    # - 一般场景: 长度 >= 5
    # - 医院场景: 若数字串后紧跟 "医院", 且长度 >= 1, 也视为需要转换
    has_long_digit_run = False
    chars = list(text)
    i = 0
    while i < len(chars):
        if not (chars[i].isascii() and chars[i].isdigit()):
            i += 1
            continue

        j = i
        while j < len(chars) and chars[j].isascii() and chars[j].isdigit():
            j += 1

        run_len = j - i
        # 通用规则: 长度 >= 5 的长数字串
        should_convert_run = run_len >= 5

        # 医院专用规则: 数字串紧挨着 "医院" 时, 无论长度多少(>=1)都做转换
        if not should_convert_run and run_len >= 1:
            suffix = text[j : j + 2]
            if suffix == "医院":
                should_convert_run = True

        if should_convert_run:
            has_long_digit_run = True
            for k in range(i, j):
                chars[k] = digit_to_cn.get(chars[k], chars[k])

        i = j

    # 若已经对某个长数字串或“医院”前数字串做了转换, 直接返回结果
    if has_long_digit_run:
        return "".join(chars)

    # 规则3: 文本中恰好有 3 个数字, 不论位置, 逐个替换为中文数字
    if digit_count == 3:
        return "".join(digit_to_cn.get(ch, ch) for ch in text)

    # 规则4: 文本仅包含 2 个数字且以这两个数字开头, 视为前缀编号, 直接截掉
    if digit_count == 2 and len(text) >= 2 and text[0].isascii() and text[1].isascii():
        if text[0].isdigit() and text[1].isdigit():
            return text[2:]

    # 规则5: 若存在“第”字且其后紧跟阿拉伯数字, 将这些数字逐个替换为中文数字
    chars_after_di = list(text)
    changed_after_di = False
    idx = 0
    while idx < len(chars_after_di):
        if chars_after_di[idx] != "第":
            idx += 1
            continue

        j = idx + 1
        while j < len(chars_after_di) and chars_after_di[j].isascii() and chars_after_di[j].isdigit():
            if chars_after_di[j] in digit_to_cn:
                chars_after_di[j] = digit_to_cn[chars_after_di[j]]
                changed_after_di = True
            j += 1

        idx = j

    if changed_after_di:
        return "".join(chars_after_di)

    return text


def remove_spaces_if_no_alpha(text: str) -> str:
    """若文本含中文且不含 ASCII 字母, 则去除文本中所有空格。

    规则:
    - 如果文本中包含中文字符且不含任何 ASCII 字母 (a-zA-Z), 则去除所有空格
    - 其他情况原样返回（含字母时保留空格, 避免破坏中英混排）
    """
    if not text:
        return ""

    has_chinese = any("\u4e00" <= ch <= "\u9fff" for ch in text)
    has_alpha = any(ch.isascii() and ch.isalpha() for ch in text)

    if has_chinese and not has_alpha:
        return text.replace(" ", "")

    return text


def remove_leading_digits_if_hospital(text: str) -> str:
    """若文本中包含“医院”且以阿拉伯数字开头，则去掉开头数字部分。

    规则:
    - 若不包含“医院”，原样返回
    - 从字符串起始位置开始，连续读取 ASCII 数字字符
      - 若没有读取到任何数字，则原样返回
      - 若读取到至少一个数字，则去掉这段前缀数字，返回剩余部分
    示例:
    - "1湖北中医药大学附属新华医院" -> "湖北中医药大学附属新华医院"
    - "01北京协和医院"              -> "北京协和医院"
    - "北京1医院"                   -> "北京1医院"  (数字不在开头, 不处理)
    """
    if not text:
        return ""

    if "医院" not in text:
        return text

    i = 0
    while i < len(text) and text[i].isascii() and text[i].isdigit():
        i += 1

    if i == 0:
        return text

    return text[i:]


def clean_cn_eng_mixed_name(text: str | None) -> str:
    """中英混合名称清洗统一入口, 按固定顺序执行清洗步骤。

    处理流程（按实际执行顺序）:
    1. `truncate_after_hao`: 若包含“号”, 按“号”分隔取后半部分（去掉地址/门牌号前缀）
    2. `strip_lone_i_suffix`: 若唯一 ASCII 字母为 i/I, 在第一个 i/I 处截断并去除尾部空白
    3. `replace_lone_o_with_zero`: 若唯一 ASCII 字母为 o/O, 将其替换为中文数字“〇”
    4. `truncate_at_gcp`: 若文本中包含 gcp/GCP 标记, 在该标记处截断, 保留前半部分
    5. `normalize_parentheses`: 规范括号相关特殊情况
    6. `normalize_cn_digits`: 按规则规范化 ASCII 数字
    7. `remove_spaces_if_no_alpha`: 若含中文且不含 ASCII 字母, 则去除所有空格
    8. `remove_leading_digits_if_hospital`: 若包含“医院”且文本以阿拉伯数字开头, 去掉开头数字
    9. `truncate_before_hospital`: 若文本中包含“医院”, 按“医院”分隔取前半部分（保留“医院”本身）
    """
    if not text:
        return ""

    # 1. 若包含“号”，按“号”分隔取后半部分
    result: str = truncate_after_hao(text)
    # 2. 若唯一 ASCII 字母为 i/I, 在第一个 i/I 处截断
    result = strip_lone_i_suffix(result)
    # 3. 若唯一 ASCII 字母为 o/O, 替换为中文数字“〇”
    result = replace_lone_o_with_zero(result)
    # 4. 若包含 gcp/GCP 标记, 在该位置截断
    result = truncate_at_gcp(result)
    # 5. 规范括号相关特殊情况
    result = normalize_parentheses(result)
    # 6. 规范数字
    result = normalize_cn_digits(result)
    # 7. 若含中文且不含 ASCII 字母, 去除空格
    result = remove_spaces_if_no_alpha(result)
    # 8. 若包含“医院”且以阿拉伯数字开头, 去掉开头数字
    result = remove_leading_digits_if_hospital(result)
    # 9. 若包含“医院”, 按“医院”分隔取前半部分
    result = truncate_before_hospital(result)

    return result
