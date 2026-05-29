"""中英混合申办方名称清洗辅助函数.

提供中英混合企业/机构名称的规则化清洗逻辑，供 ``4_cn_eng_mixed_cleansing`` worker 调用。

扩展方式：
- 每条清洗规则实现为一个独立函数：``rule_xxx(text: str) -> str``
- 在 ``clean_cn_eng_mixed_name`` 中按固定顺序显式调用，并在调用处写清规则说明
- 规则函数应保证：空输入返回 ``""``，非空输入返回处理后的字符串（不抛异常）
"""

from __future__ import annotations

import re

# 阿拉伯数字 → 中文数字单字符（0 使用「〇」，与 ethic 侧一致）
_DIGIT_TO_CN: dict[str, str] = {
    "0": "〇",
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


def rule_strip_whitespace(text: str) -> str:
    """规则：去除首尾空白.

    Args:
        text: 当前名称文本

    Returns:
        去除首尾空白后的文本
    """
    return text.strip()


def rule_normalize_digits_to_chinese(text: str) -> str:
    """规则：将阿拉伯数字逐位转换为中文数字.

    满足以下任一条件时，对连续数字段内每一位做替换（0→〇，1→一，…，9→九）：

    1. 连续段长度 ≥ 2（如 ``81`` → ``八一``，``307`` → ``三〇七``）
    2. 全文中仅出现 1 个阿拉伯数字、无其他数字（如 ``4 广东省人民医院`` → ``四 广东省人民医院``，
       单独 ``1`` → ``一``）

    不满足上述条件的多段单数字（如 ``1a2`` 中的两个 ``1`` 与 ``2``）保持阿拉伯数字不变。

    Args:
        text: 当前名称文本

    Returns:
        转换后的文本

    Example:
        - ``"中国人民解放军第81医院"`` -> ``"中国人民解放军第八一医院"``
        - ``"中国人民解放军第307医院"`` -> ``"中国人民解放军第三〇七医院"``
        - ``"4 广东省人民医院"`` -> ``"四 广东省人民医院"``
        - ``"1"`` -> ``"一"``
        - ``"1a2"`` -> ``"1a2"``（全文 2 个数字且不相邻，不转换）
    """
    if not text:
        return ""

    digit_count = sum(1 for ch in text if ch.isdigit())
    chars = list(text)
    i = 0
    while i < len(chars):
        if not chars[i].isdigit():
            i += 1
            continue
        j = i
        while j < len(chars) and chars[j].isdigit():
            j += 1
        run_len = j - i
        if run_len >= 2 or digit_count == 1:
            for k in range(i, j):
                chars[k] = _DIGIT_TO_CN.get(chars[k], chars[k])
        i = j
    return "".join(chars)


def rule_remove_english_when_mixed(text: str) -> str:
    """规则：中英混排时去掉英文字母，并删除全部空白.

    仅当文本同时含 CJK 汉字与拉丁字母（a-zA-Z）时生效：
    1. 将每个英文字母替换为空格
    2. 删除首尾及中间所有空白（含因替换产生的空格）

    纯中文、纯英文、仅数字等情形不处理。

    Args:
        text: 当前名称文本

    Returns:
        处理后的文本

    Example:
        - ``"北京协和医院 Beijing"`` -> ``"北京协和医院"``
        - ``"Pfizer 北京"`` -> ``"北京"``
        - ``"北京协和医院"`` -> ``"北京协和医院"``（无英文，不变）
        - ``"Pfizer Inc."`` -> ``"Pfizer Inc."``（无中文，不变）
    """
    if not text:
        return ""

    has_chinese = bool(re.search(r"[\u4e00-\u9fff]", text))
    has_english = bool(re.search(r"[a-zA-Z]", text))
    if not (has_chinese and has_english):
        return text

    result = re.sub(r"[a-zA-Z]", " ", text)
    result = re.sub(r"\s+", "", result)
    return result


def rule_replace_lenticular_close_and_question_to_space(text: str) -> str:
    """规则：全角右方头括号与问号替换.

    - ``〕`` → 半角右括号 ``)``
    - ``?`` → 空格

    Args:
        text: 当前名称文本

    Returns:
        替换后的文本

    Example:
        - ``"某某公司（分公司〕"`` -> ``"某某公司（分公司)"``
        - ``"某某公司?北京"`` -> ``"某某公司 北京"``
    """
    if not text:
        return ""
    result = text.replace("〕", ")")
    result = result.replace("?", " ")
    return result


def rule_remove_all_whitespace(text: str) -> str:
    """规则：删除文本中全部空白（首尾及中间）.

    Args:
        text: 当前名称文本

    Returns:
        去除全部空白后的文本

    Example:
        - ``" 北京 协和 医院 "`` -> ``"北京协和医院"``
        - ``"某某公司 北京"`` -> ``"某某公司北京"``
    """
    if not text:
        return ""
    return re.sub(r"\s+", "", text)


def rule_pick_segment_with_company(text: str) -> str:
    """规则：按 ``;``、``,`` 或 ``:`` 拆分后选取含「公司」的片段，否则取第一段.

    1. 使用 ``;``、``,``、``:`` 将文本拆成片段数组
    2. 遍历片段，若某段含「公司」则取该段（取首个匹配）
    3. 若均不含「公司」，则取第一个非空片段
    4. 无上述分隔符时原样返回

    Args:
        text: 当前名称文本

    Returns:
        选取后的单段文本

    Example:
        - ``"Pfizer,北京某某公司"`` -> ``"北京某某公司"``
        - ``"申办方:北京某某公司"`` -> ``"北京某某公司"``
        - ``"北京协和;上海复旦"`` -> ``"北京协和"``（均无「公司」，取第一段）
        - ``"北京协和医院"`` -> ``"北京协和医院"``（无分隔符，不变）
    """
    if not text:
        return ""
    if ";" not in text and "," not in text and ":" not in text:
        return text

    parts = [part.strip() for part in re.split(r"[;,:]", text) if part.strip()]
    if not parts:
        return text.strip()

    for part in parts:
        if "公司" in part:
            return part
    return parts[0]


def rule_take_first_company(text: str) -> str:
    """规则：多个企业名称连写时，按分隔符截取第一家.

    1. 按空白及 ``;``、``,``、``:``、``。``、``、`` 等分隔符拆成片段
    2. 若存在 2 段及以上且其中至少 2 段含「公司」，取第一段
    3. 无上述分隔符时不处理

    适用于 normalize 后 ``、`` 已变为空格、或仍保留顿号的并列企业名称。

    Args:
        text: 当前名称文本

    Returns:
        截取后的文本；单个企业或无分隔符时原样返回

    Example:
        - ``"成都百利多特生物药业有限责任公司 四川百利药业有限责任公司"``
          -> ``"成都百利多特生物药业有限责任公司"``
        - ``"中国北京同仁堂(集团)有限责任公司北京中药二厂、吉林亚泰(集团)股份有限公司药物研发中心"``
          -> ``"中国北京同仁堂(集团)有限责任公司北京中药二厂"``
        - ``"成都迈科康生物科技有限公司;上海迈科康生物科技有限公司"``
          -> ``"成都迈科康生物科技有限公司"``
        - ``"北京某某公司(分公司)"`` -> ``"北京某某公司(分公司)"``（无分隔符，不变）
        - ``"北京协和医院"`` -> ``"北京协和医院"``（无「公司」，不变）
    """
    if not text or "公司" not in text:
        return text

    parts = [part.strip() for part in re.split(r"[\s;,:：。、]+", text) if part.strip()]
    if len(parts) < 2:
        return text

    company_part_count = sum(1 for part in parts if "公司" in part)
    if company_part_count < 2:
        return text

    return parts[0]


def rule_strip_outer_parentheses(text: str) -> str:
    """规则：去除首尾半角圆括号 ``()``.

    从字符串两端反复剥除 ``(``、``)``，直至首尾不再出现上述字符。

    Args:
        text: 当前名称文本

    Returns:
        去除首尾括号后的文本

    Example:
        - ``"(北京某某公司)"`` -> ``"北京某某公司"``
        - ``"((北京某某公司))"`` -> ``"北京某某公司"``
        - ``"(北京(分)公司)"`` -> ``"北京(分)公司"``（仅去最外层）
        - ``"北京某某公司"`` -> ``"北京某某公司"``（无括号，不变）
    """
    if not text:
        return ""
    return text.strip("()")


# ---------------------------------------------------------------------------
# 后续在此文件追加 rule_* 函数，并在 clean_cn_eng_mixed_name 中按序调用
# ---------------------------------------------------------------------------


def clean_cn_eng_mixed_name(text: str | None) -> str:
    """中英混合申办方名称清洗统一入口.

    按下方注释顺序依次应用各条 ``rule_*`` 函数；顺序会影响最终结果。
    某条规则无匹配时，对应函数应原样返回入参文本。

    Args:
        text: 待清洗的 clean_name（可能为 None 或仅空白）

    Returns:
        清洗后的名称；输入为空时返回空字符串
    """
    if not text:
        return ""

    # region 1. 初始化
    result = text.strip()
    # endregion

    # region 2. 按序执行清洗规则（新增规则时在此追加调用与注释）
    # 规则 1：去除首尾空白
    result = rule_strip_whitespace(result)

    # 规则 2：连续 2 位及以上数字、或全文仅 1 个数字 → 逐位转中文数字
    result = rule_normalize_digits_to_chinese(result)

    # 规则 3：同时含中文与英文 → 英文替为空格后去掉全部空白
    result = rule_remove_english_when_mixed(result)

    # 规则 4：〕 → )，? → 空格
    result = rule_replace_lenticular_close_and_question_to_space(result)

    # 规则 5：按 ; 或 , 或 : 拆分，优先取含「公司」的片段，否则取第一段
    result = rule_pick_segment_with_company(result)

    # 规则 6：多个企业连写（空格/顿号等分隔）时，取第一家
    result = rule_take_first_company(result)

    # 规则 7：去除首尾半角圆括号 ()
    result = rule_strip_outer_parentheses(result)

    # endregion

    # region 3. 收尾：去掉全部空白（首尾及中间）
    result = rule_remove_all_whitespace(result)
    # endregion

    return result
