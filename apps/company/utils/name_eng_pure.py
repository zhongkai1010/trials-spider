"""纯英文申办方名称清洗辅助函数.

提供纯英文企业/机构名称的规则化清洗逻辑，供 ``6_eng_pure_cleansing`` worker 调用。

扩展方式：
- 每条清洗规则实现为一个独立函数：``rule_xxx(text: str) -> str``
- 在 ``clean_eng_pure_name`` 中按固定顺序显式调用，并在调用处写清规则说明
- 规则函数应保证：空输入返回 ``""``，非空输入返回处理后的字符串（不抛异常）
"""

from __future__ import annotations

from collections.abc import Sequence

# ``clean_eng_pure_name`` 默认按以下标记截取（取最先出现者之前，不含标记；长标记优先）
_ENG_PURE_SPLIT_MARKERS: tuple[str, ...] = (
    " co. ltd",
    " co ltd",
    " pte. ltd",
    " pte ltd",
    " llc",
    " inc",
    " gmbh",
    " limited",
    " corporation",
    " ltd",
    " (",
)


def _find_earliest_marker(
    text: str,
    markers: Sequence[str],
    *,
    case_insensitive: bool = False,
) -> tuple[int, str] | None:
    """在文本中查找最先出现的标记；同位置优先更长标记。"""
    search_text = text.lower() if case_insensitive else text
    best_index: int | None = None
    best_marker: str | None = None

    for marker in markers:
        if not marker:
            continue
        search_marker = marker.lower() if case_insensitive else marker
        index = search_text.find(search_marker)
        if index < 0:
            continue
        if best_index is None:
            best_index = index
            best_marker = marker
            continue
        if index < best_index:
            best_index = index
            best_marker = marker
            continue
        if index == best_index and best_marker is not None and len(marker) > len(best_marker):
            best_marker = marker

    if best_index is None or best_marker is None:
        return None
    return best_index, best_marker


def rule_take_prefix_through_earliest_marker(
    text: str,
    markers: Sequence[str] = _ENG_PURE_SPLIT_MARKERS,
    *,
    case_insensitive: bool = True,
) -> str:
    """规则：按指定标记中最早出现者拆分，保留该标记之前的片段（不含标记）.

    在文本中查找 ``markers`` 里最先出现的片段（同位置取更长标记，如 ``co ltd`` 优先于 ``ltd``），
    截断并丢弃该标记及其后内容。

    Args:
        text: 当前名称文本
        markers: 用于拆分的标记字符串序列
        case_insensitive: 是否不区分大小写匹配（英文名称默认 ``True``）

    Returns:
        截取后的文本；无标记时原样返回

    Example:
        - ``"beijing yeedozencom healthcare science technology co ltd"``
          -> ``"beijing yeedozencom healthcare science technology"``
        - ``"novartis singapore pharmaceutical manufacturing pte ltd"``
          -> ``"novartis singapore pharmaceutical manufacturing"``
        - ``"pfizer manufacturing deutschland gmbh (betriebsstatte freiburg) abbott"``
          -> ``"pfizer manufacturing deutschland"``（最先命中 `` gmbh``）
        - ``"Pfizer"`` -> 不变（无标记）
    """
    if not text or not markers:
        return text

    found = _find_earliest_marker(text, markers, case_insensitive=case_insensitive)
    if found is None:
        return text

    index, _marker = found
    result = text[:index].rstrip()
    if not result:
        return text
    return result


def clean_eng_pure_name(text: str | None) -> str:
    """纯英文申办方名称清洗统一入口.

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
    # 规则 1：按指定标记最先出现者截取标记之前（不含标记，不区分大小写）
    result = rule_take_prefix_through_earliest_marker(
        result,
        markers=_ENG_PURE_SPLIT_MARKERS,
        case_insensitive=True,
    )
    # endregion

    return result
