"""CFDi 机构名别名提取辅助函数。

将 `split_name_to_aliases` 等逻辑从 `name_cfdi.py` 迁移到独立模块，避免耦合。
"""

from __future__ import annotations

from common.name_normalize import normalize_name
from utils.name_cfdi import clean_name


def _index_of_matching_close_paren(text: str, open_index: int) -> int:
    """从 `open_index` 处的 `(` 起，找到与其配对的 `)` 下标。

    嵌套括号时用深度计数，避免「第一个 `(` 配第一个 `)`」截断内层。

    Args:
        text: 完整字符串。
        open_index: 左括号 `(` 的下标。

    Returns:
        配对右括号下标；无法配对时返回 -1。
    """
    if open_index < 0 or open_index >= len(text):
        return -1
    if text[open_index] != "(":
        return -1

    depth = 0
    i = open_index
    while i < len(text):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1

    return -1


def _append_tokens_split_by_space_when_no_both_parens(
    institution_name: str,
    result: list[str],
) -> None:
    """当文本不同时包含半角 `(` 与 `)` 时，按空格拆分并去重追加到 result。

    若 `(` 与 `)` 同时出现在文本中，视为已有括号结构，跳过本逻辑。
    否则若存在半角空格，则按空格拆分；各片段去首尾空白并去首尾 `(` / `)`，
    非空且尚未在 result 中则追加。

    Args:
        institution_name: 待拆分的名称文本；在 `split_name_to_aliases` 中传入
            `normalize_name` 之后的结果，使本逻辑在规范化之后执行。
        result: 候选别名列表（就地修改）。
    """
    text = (institution_name or "").strip()
    if not text:
        return
    if "(" in text and ")" in text:
        return
    if " " not in text:
        return

    # region 按空格拆分并去重追加
    for part in text.split(" "):
        token = part.strip()
        token = token.strip("()").strip()
        if not token:
            continue
        if token in result:
            continue
        result.append(token)
    # endregion


def _append_parentheses_inner_or_normalize_fallback(
    normalized_text: str,
    result: list[str],
) -> None:
    """若规范化文本同时含半角 `(` 与 `)`，提取「首处 `(` 与其配对 `)`」之间的文本并写入 result。

    嵌套括号时用深度配对，避免内层先闭合导致截成 `...(` 未闭合的残缺串。

    - 括号内有效内容（去首尾空白与首尾 `(` / `)` 后）长度 <= 4：
      不向 result 追加括号内片段，也不追加规范化全文（不处理）。
    - 长度 > 4：若内含半角空格则按空格拆分后逐项写入，否则整段写入；
      写入前均去除首尾空白及首尾 `(` / `)`，并与 result 去重。

    Args:
        normalized_text: `normalize_name` 之后的文本（strip 后）。
        result: 候选别名列表（就地修改）。
    """
    text = (normalized_text or "").strip()
    if not text:
        return
    if "(" not in text or ")" not in text:
        return

    # region 定位首处 `(` 及其配对 `)`，取出内部文本
    left = text.find("(")
    if left < 0:
        return

    right = _index_of_matching_close_paren(text, left)
    if right < 0:
        return

    inner_raw = text[left + 1 : right]
    core = inner_raw.strip()
    core = core.strip("()").strip()
    # endregion

    # region 短内容：不写入 result（过短括号内文本忽略）
    if len(core) <= 4:
        return
    # endregion

    # region 长内容：按是否含空格拆分并追加
    if " " in core:
        for part in core.split(" "):
            token = part.strip()
            token = token.strip("()").strip()
            if not token:
                continue
            if token in result:
                continue
            result.append(token)
    else:
        token = core.strip()
        token = token.strip("()").strip()
        if not token:
            return
        if token in result:
            return
        result.append(token)
    # endregion


def split_name_to_aliases(institution_name: str) -> list[str]:
    """从机构名称中提取候选别名片段。

    流程：
    1) `clean_name` 得到候选别名并写入 result
    2) `normalize_name` 仅用于后续步骤，不单独写入 result
    3) 在规范化后的文本上：若存在成对半角括号则提取括号内内容并按规则写入 result
    4) 若无成对半角括号则按空格拆分并去重写入 result

    Args:
        institution_name: 原始机构名称文本。

    Returns:
        候选别名片段列表；若无候选则返回 `[原始名称]`。
    """
    text = (institution_name or "").strip()
    if not text:
        return []
    result = []

    # 清洗后作为候选别名
    raw_clean_name = clean_name(text)
    result.append(raw_clean_name)

    raw_normalize_name = normalize_name(text)
    raw_normalize_name = raw_normalize_name.strip()

    # 规范化后若存在成对半角括号则提取括号内内容并按规则写入 result
    _append_parentheses_inner_or_normalize_fallback(raw_normalize_name, result)

    # 规范化后若无成对半角括号则按空格拆分并去重写入 result
    _append_tokens_split_by_space_when_no_both_parens(raw_normalize_name, result)

    return result
