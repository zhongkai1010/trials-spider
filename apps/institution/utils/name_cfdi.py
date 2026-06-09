from common.name_normalize import normalize_name


def _truncate_before_first_space(text: str) -> str:
    """若文本包含空格，则取空格前的部分；否则返回原文本。

    Args:
        text: 需要截断的字符串（建议已完成 strip）。

    Returns:
        截断后的字符串；若未发现空格则原样返回。
    """
    if " " not in text:
        return text
    return text.split(" ", 1)[0]


def _truncate_before_first_paren(text: str) -> str:
    """若文本包含 '('，按第一个括号分隔取前半段。

    Args:
        text: 需要截断的字符串（建议已完成 strip）。

    Returns:
        截断后的字符串；若未发现括号则原样返回。
    """
    # 若存在右括号，通常表示括号片段更完整；此处跳过避免误截断。
    if ")" in text:
        return text

    idx = text.find("(")
    if idx < 0:
        return text
    return text[:idx]


def _truncate_before_first_paren_when_trailing_paren(text: str) -> str:
    """若包含 '(' 且文本以 ')' 结尾：按第一个 '(' 分隔取前半段。

    Args:
        text: 需要判断/截断的字符串（建议已完成 strip）。

    Returns:
        截断后的字符串；若不满足条件则返回原文本。
    """
    if "(" not in text:
        return text
    if not text.endswith(")"):
        return text
    idx = text.find("(")
    if idx < 0:
        return text
    return text[:idx]


def _replace_o_with_zero_if_lone_o(text: str) -> str:
    """若字符串中的 ASCII 字母全部是 'o'（不含其他字母），则将所有 'o' 替换为中文数字 '〇'。

    Args:
        text: 需要判断/替换的字符串（建议已完成 strip）。

    Returns:
        替换后的字符串；若不满足条件则返回原文本。
    """
    alpha_chars = [ch for ch in text if ch.isalpha() and ch.isascii()]
    if alpha_chars and all(ch in ("o", "O") for ch in alpha_chars):
        return text.replace("o", "\u3007").replace("O", "\u3007")
    return text


def _truncate_before_first_yaowu(text: str) -> str:
    """若文本包含“药物”，按“药物”分隔取前面文本。

    Args:
        text: 需要判断/截断的字符串（建议已完成 strip）。

    Returns:
        截断后的字符串；若未发现“药物”则原样返回。
    """
    marker = "药物"
    if marker not in text:
        return text
    idx = text.find(marker)
    if idx < 0:
        return text
    return text[:idx]


def clean_name(text: str | None) -> str:
    """CFDi 场景的机构名清洗统一入口：先通用 normalize_name，再提取主实体 + 处理末尾括号别名。

    规则：
    1) 先通用 `normalize_name` 规范化（繁简/全半角/噪声词/大小写等）
    2) 提取“第一个机构实体”：括号内空格不截断；括号外遇空白截断
    3) 若提取结果以括号结尾且包含左括号，认为末尾括号为“别名后缀”，截掉

    示例：
    - 随州市中心医院(湖北医药学院附属随州医院) -> 随州市中心医院
    - 山东省第二人民医院(山东省耳鼻喉医院 山东省耳鼻喉研究所) -> 山东省第二人民医院
    """
    # 先做通用名称规范化（繁简/全半角/噪声词/大小写等）
    result = normalize_name(text or "").strip()

    # region CFDI 文本结构处理（必须放在 clean_name 最后阶段）
    # 1) 若包含 '(' 且以 ')' 结尾：按第一个 '(' 截断取前半段
    result = _truncate_before_first_paren_when_trailing_paren(result)

    # 2) 若包含空格：按空格截断，只保留前半段
    result = _truncate_before_first_space(result)

    # 3) 若包含 '('：若文本含 ')' 则跳过；否则按第一个 '(' 截断
    result = _truncate_before_first_paren(result)

    # 4) 若 ASCII 字母仅由 'o' 组成：将所有 'o' 替换为中文数字 '〇'
    result = _replace_o_with_zero_if_lone_o(result)

    # 5) 若包含“药物”：截断取前半段
    result = _truncate_before_first_yaowu(result)
    # endregion

    return result.strip()
