"""中英混合名称清洗辅助函数。"""

from __future__ import annotations


def strip_lone_i_suffix(text: str) -> str:
    """若字符串中的字母全部是 'i'（不含其他字母），则在第一个 'i' 处截断，取前面部分。

    规则：
    - 统计字符串中所有 ASCII 字母 (a-zA-Z)
    - 如果所有字母都是 'i' 或 'I'（即不含其他字母），则在第一个 'i' 处截断，取前半段并去除尾部空白
    - 如果不含任何字母，原样返回
    - 如果含有非 i/I 的字母，原样返回

    示例：
    - "北京协和医院院区i"               -> "北京协和医院院区"
    - "上海瑞金医院 i 内科"             -> "上海瑞金医院"       (取第一个 'i' 前面部分)
    - "第二〇五医院ii"                  -> "第二〇五医院"       (多个 'i' 也处理)
    - "Beijing Hospital"               -> "Beijing Hospital"  (含其他字母，不处理)
    - "北京协和医院"                    -> "北京协和医院"       (无字母，不处理)

    Args:
        text: 输入字符串

    Returns:
        str: 处理后的字符串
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

    规则：
    - 统计字符串中所有字母 (a-zA-Z)
    - 如果所有字母都是 'o' 或 'O'（即不含其他字母），则将 'o' 替换为 '〇'
    - 如果不含任何字母，原样返回
    - 如果含有非 o/O 的字母，原样返回

    示例：
    - "山东省第二〇五医院o" -> "山东省第二〇五医院〇"  (唯一字母是 'o'，替换)
    - "北京三o一医院"       -> "北京三〇一医院"        (唯一字母是 'o'，替换)
    - "第二oo五医院"        -> "第二〇〇五医院"        (多个 'o' 也替换)
    - "Beijing Hospital"   -> "Beijing Hospital"    (含其他字母，不处理)
    - "北京协和医院ABC"     -> "北京协和医院ABC"       (含其他字母，不处理)
    - "北京协和医院"        -> "北京协和医院"           (无字母，不处理)

    Args:
        text: 输入字符串

    Returns:
        str: 处理后的字符串
    """
    if not text:
        return ""

    alpha_chars = [ch for ch in text if ch.isalpha() and ch.isascii()]
    if alpha_chars and all(ch in ("o", "O") for ch in alpha_chars):
        return text.replace("o", "\u3007")

    return text


def truncate_after_hospital(text: str) -> str:
    """若字符串包含"医院"，则在第一个"医院"处截断，保留"医院"及其前面的内容。

    规则：
    - 如果字符串中包含"医院"，取第一个"医院"及其前面部分
    - 如果不包含"医院"，原样返回

    示例：
    - "北京协和医院PUMCH院区"             -> "北京协和医院"
    - "上海瑞金医院RJH内科门诊部"         -> "上海瑞金医院"
    - "中山大学附属第一医院east wing"     -> "中山大学附属第一医院"
    - "北京大学第三医院第二医院"           -> "北京大学第三医院"  (取第一个"医院")
    - "Beijing Hospital"                 -> "Beijing Hospital"  (无"医院"，不处理)

    Args:
        text: 输入字符串

    Returns:
        str: 处理后的字符串
    """
    if not text:
        return ""

    keyword = "医院"
    idx = text.find(keyword)
    if idx >= 0:
        return text[: idx + len(keyword)]

    return text


def strip_trailing_parentheses(text: str) -> str:
    """去除字符串末尾的括号及其内容（支持嵌套和未闭合），中间的括号保持不变。

    支持半角 ``()``，可连续出现多组，可嵌套，也支持未闭合的 ``(`` 和多余的 ``)``。

    规则：
    - 末尾多余的 ``)`` ：如果 ``)`` 总数 > ``(`` 总数，先剥离末尾多余的 ``)``
    - 末尾未闭合的 ``(内容`` ：从该 ``(`` 处截断
    - 末尾闭合的 ``(内容)`` ：逆向按深度匹配完整括号组并删除（支持嵌套）
    - 以上三步循环执行，直到末尾不再有括号
    - 如果括号出现在字符串中间（后面还有其他非括号字符），则保留不动
    - 去除后对结果做 strip 处理

    示例：
    - "北京协和医院(PUMCH)"             -> "北京协和医院"
    - "北京协和医院(院区一)(院区二)"     -> "北京协和医院"
    - "山东第一医科大学第一附属医院(山东省千佛山医院"
      -> "山东第一医科大学第一附属医院"   (未闭合括号也去除)
    - "青岛山大齐鲁医院 (山东大学齐鲁医院(青岛))"
      -> "青岛山大齐鲁医院"              (嵌套括号整组去除)
    - "广东省中医院(广州中医药大学第二附属医院))"
      -> "广东省中医院"                  (多余的 ) 先剥离再处理)
    - "北京(朝阳)协和医院"               -> "北京(朝阳)协和医院"    (括号在中间，不处理)
    - "北京(朝阳)协和医院(PUMCH)"       -> "北京(朝阳)协和医院"    (仅去除末尾括号)
    - "山西省肿瘤医院 (A)(B(C) D)"      -> "山西省肿瘤医院"        (嵌套括号全部去除)
    - "北京协和医院"                     -> "北京协和医院"            (无括号，不处理)

    Args:
        text: 输入字符串

    Returns:
        str: 处理后的字符串
    """
    if not text:
        return ""

    s = text.rstrip()

    changed = True
    while changed:
        changed = False

        # 阶段0：去除末尾多余的 ) —— ) 总数 > ( 总数时，剥离末尾多余的 )
        open_count = s.count("(")
        close_count = s.count(")")
        if close_count > open_count and s.endswith(")"):
            s = s[: -(close_count - open_count)].rstrip()
            changed = True
            continue

        # 阶段1：去除末尾未闭合的 ( —— 最后一个 ( 后面没有 ) 则截断
        last_open = s.rfind("(")
        if last_open >= 0 and s.rfind(")") < last_open:
            s = s[:last_open].rstrip()
            changed = True
            continue

        # 阶段2：去除末尾闭合的括号组（支持嵌套）
        if not s.endswith(")"):
            break

        i = len(s) - 1
        while i >= 0 and s[i] == ")":
            depth = 0
            save_i = i
            while i >= 0:
                if s[i] == ")":
                    depth += 1
                elif s[i] == "(":
                    depth -= 1
                    if depth == 0:
                        i -= 1
                        break
                i -= 1
            else:
                # 括号不平衡，停止本阶段
                i = save_i
                break

            # 跳过组与组之间的空白
            while i >= 0 and s[i].isspace():
                i -= 1

        new_s = s[: i + 1].rstrip()
        if new_s != s:
            s = new_s
            changed = True

    return s.strip()


def remove_spaces_if_no_alpha(text: str) -> str:
    """若文本含中文且不含 ASCII 字母，则去除文本中所有空格。

    规则：
    - 如果文本中包含中文字符且不含任何 ASCII 字母 (a-zA-Z)，则去除所有空格
    - 其他情况原样返回（含字母时保留空格，避免破坏中英混排）

    示例：
    - "北京 协和 医院"         -> "北京协和医院"         (有中文无字母，去空格)
    - "第 二 〇 五 医院"       -> "第二〇五医院"         (有中文无字母，去空格)
    - "北京协和医院 100号"     -> "北京协和医院100号"     (有中文无字母，去空格)
    - "北京协和医院 PUMCH"     -> "北京协和医院 PUMCH"   (含字母，不处理)
    - "Beijing Hospital"      -> "Beijing Hospital"     (无中文，不处理)
    - "北京协和医院"           -> "北京协和医院"          (无空格，不处理)

    Args:
        text: 输入字符串

    Returns:
        str: 处理后的字符串
    """
    if not text:
        return ""

    has_chinese = any("\u4e00" <= ch <= "\u9fff" for ch in text)
    has_alpha = any(ch.isascii() and ch.isalpha() for ch in text)

    if has_chinese and not has_alpha:
        return text.replace(" ", "")

    return text


def normalize_cn_digits(text: str) -> str:
    """按规则规范化文本中的阿拉伯数字.

    规则:
    - 若文本中出现的 ASCII 数字全部为 "0"(可以是多个 0), 且没有其他数字, 则将所有 "0" 替换为中文数字 "〇".
    - 若文本中存在连续数字串, 且长度 >= 5, 则将该数字串逐位替换为中文数字(0->〇, 1->一, ... , 9->九).
    - 若文本中包含 3 个 ASCII 数字, 则将这 3 个数字逐个替换为中文数字(0->〇, 1->一, ... , 9->九).
    - 若文本中仅包含 2 个 ASCII 数字, 且文本以这 2 个数字开头, 则去掉开头的 2 个数字.

    注意:
    - 仅统计 ASCII 数字(0-9), 其他字符(如全角数字)不在本函数处理范围内.

    Args:
        text: 输入字符串.

    Returns:
        str: 处理后的字符串.
    """
    if not text:
        return ""

    digits = [ch for ch in text if ch.isascii() and ch.isdigit()]
    digit_count = len(digits)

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

    # 连续数字串长度 >= 5 时, 将该数字串逐位替换为中文数字.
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
        if run_len >= 5:
            has_long_digit_run = True
            for k in range(i, j):
                chars[k] = digit_to_cn.get(chars[k], chars[k])

        i = j

    if has_long_digit_run:
        return "".join(chars)

    if digit_count == 3:
        return "".join(digit_to_cn.get(ch, ch) for ch in text)

    if digit_count == 2 and len(text) >= 2 and text[0].isascii() and text[1].isascii():
        if text[0].isdigit() and text[1].isdigit():
            return text[2:]

    return text


def clean_cn_eng_mixed_name(text: str | None) -> str:
    """中英混合名称清洗统一入口（规则化清洗），按固定顺序执行清洗步骤。

    处理流程（按实际执行顺序）：
    1. `strip_trailing_parentheses`：去除末尾括号及其内容，支持嵌套和未闭合括号。
    2. `truncate_after_hospital`：若包含“医院”，在第一个“医院”处截断（保留“医院”）。
    3. `replace_lone_o_with_zero`：若唯一 ASCII 字母为 o/O，将其替换为中文数字“〇”。
    4. `strip_lone_i_suffix`：若唯一 ASCII 字母为 i/I，在第一个 i/I 处截断并去除尾部空白。
    5. `normalize_cn_digits`：按规则规范化 ASCII 数字（例如长数字串、全 0、3 位数字等）。
    6. `remove_spaces_if_no_alpha`：若含中文且不含 ASCII 字母，则去除所有空格。

    说明：
    - 本函数只做规则化裁剪与字符替换，不负责地址解析或中英文分段提取。
    - 输入为 `None` / 空字符串（或其他假值）时，返回空字符串。

    示例：
    - "北京市海淀区7号北京协和医院PUMCH院区" -> "北京协和医院"
    - "山东省第二〇五医院o" -> "山东省第二〇五医院〇"
    - "北京协和医院PUMCH院区i" -> "北京协和医院"
    - "北京协和医院 PUMCH" -> "北京协和医院"

    Args:
        text: 输入的机构名称，可能包含中文、英文、数字、空格、括号等；允许为 `None`。

    Returns:
        str: 清洗后的名称。
    """
    if not text:
        return ""

    # 1. 去除末尾括号
    result: str = strip_trailing_parentheses(text)
    # 2. 若包含“医院”，在第一个“医院”处截断（保留“医院”）
    result = truncate_after_hospital(result)
    # 3. 若唯一 ASCII 字母为 o/O，将其替换为中文数字“〇”
    result = replace_lone_o_with_zero(result)
    # 4. 若唯一 ASCII 字母为 i/I，在第一个 i/I 处截断并去除尾部空白
    result = strip_lone_i_suffix(result)
    # 5. 按规则规范化 ASCII 数字（例如长数字串、全 0、3 位数字等）
    result = normalize_cn_digits(result)
    # 6. 若含中文且不含 ASCII 字母，则去除所有空格
    result = remove_spaces_if_no_alpha(result)

    return result
