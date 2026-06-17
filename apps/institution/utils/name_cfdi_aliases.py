"""CFDi 机构名别名提取辅助函数。

从机构名称中提取多个候选医院名称，支持括号内别名、空格/顿号/分号/斜杠分隔的多名称等模式。
"""

from __future__ import annotations

import re

from common.name_normalize import normalize_name


def _split_by_spaces(text: str) -> list[str]:
    """按空白字符拆分文本，返回非空片段列表。

    Args:
        text: 待拆分的文本。

    Returns:
        非空片段列表。
    """
    return [s.strip() for s in text.split() if s.strip()]


def _extract_all_paren_contents(text: str) -> list[str]:
    """提取文本中所有半角括号 (...) 内的内容。

    Args:
        text: 可能包含半角括号的文本。

    Returns:
        括号内容列表，无括号时返回空列表。
    """
    return re.findall(r"\(([^)]*)\)", text)


def _remove_all_paren_content(text: str) -> str:
    """移除文本中所有半角括号及括号内内容，替换为空格。

    Args:
        text: 可能包含半角括号的文本。

    Returns:
        移除括号后的文本（括号位置替换为空格，避免相邻文本粘连）。
    """
    return re.sub(r"\([^)]*\)", " ", text)


def split_name_to_aliases(institution_name: str) -> list[str]:
    """从 CFDI 机构名称中提取多个候选医院名称。

    处理流程：
    1. 空值校验
    2. normalize_name 规范化（繁转简/全角转半角/分隔符转空格等）
    3. 提取所有括号内别名内容
    4. 移除括号后按空格拆分主文本，提取主名称
    5. 括号内容按空格拆分，提取别名
    6. 合并去重，过滤过短名称（< 4 字符）
    7. 若结果为空则返回原始名称

    normalize_name 已将顿号 ``、``、分号 ``；``、斜杠 ``/`` 等分隔符统一转为空格，
    全角括号 ``（）`` 转为半角 ``()``，因此本函数只需处理空格和半角括号两种结构。

    Args:
        institution_name: 原始机构名称文本。

    Returns:
        候选医院名称列表；若无候选则返回 ``[原始名称]``。
    """
    text = (institution_name or "").strip()
    if not text:
        return []

    result: list[str] = []

    # region 步骤1: 规范化文本（分隔符统一为空格，括号统一为半角）
    normalized = normalize_name(text).strip()
    # endregion

    # region 步骤2: 提取所有括号内别名内容
    paren_contents = _extract_all_paren_contents(normalized)
    # endregion

    # region 步骤3: 移除括号后按空格拆分主文本
    main_text = _remove_all_paren_content(normalized)
    for seg in _split_by_spaces(main_text):
        if len(seg) >= 4 and seg not in result:
            result.append(seg)
    # endregion

    # region 步骤4: 括号内容按空格拆分提取别名
    for content in paren_contents:
        for seg in _split_by_spaces(content):
            seg = seg.strip("()").strip()
            if len(seg) >= 4 and seg not in result:
                result.append(seg)
    # endregion

    if not result:
        result.append(text)

    return result
