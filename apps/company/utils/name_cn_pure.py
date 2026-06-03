"""纯中文申办方名称清洗辅助函数.

提供纯中文企业/机构名称的规则化清洗逻辑，供 ``5_cn_pure_cleansing`` worker 调用。

扩展方式：
- 每条清洗规则实现为一个独立函数：``rule_xxx(text: str) -> str``
- 在 ``clean_cn_pure_name`` 中按固定顺序显式调用，并在调用处写清规则说明
- 规则函数应保证：空输入返回 ``""``，非空输入返回处理后的字符串（不抛异常）
"""

from __future__ import annotations

from collections.abc import Sequence

# ``clean_cn_pure_name`` 默认按以下标记截取（取最先出现者之前一段，含该标记）
_CN_PURE_SPLIT_MARKERS: tuple[str, ...] = (
    "公司",
    "株式会",
)


def _find_earliest_marker(text: str, markers: Sequence[str]) -> tuple[int, str] | None:
    """在文本中查找最先出现的标记，返回其起始下标与标记字符串。"""
    earliest_index: int | None = None
    matched_marker: str | None = None

    for marker in markers:
        if not marker:
            continue
        index = text.find(marker)
        if index < 0:
            continue
        if earliest_index is None or index < earliest_index:
            earliest_index = index
            matched_marker = marker

    if earliest_index is None or matched_marker is None:
        return None
    return earliest_index, matched_marker


def rule_take_first_company(
    text: str,
    markers: Sequence[str] = _CN_PURE_SPLIT_MARKERS,
) -> str:
    """规则：按指定标记中最早出现者拆分，保留前半段（含该标记）.

    在文本中查找 ``markers`` 里最先出现的片段，截断并保留其之前的内容及该标记本身；
    若无任何标记或截断后与原串相同则原样返回。

    Args:
        text: 当前名称文本
        markers: 用于拆分的标记字符串序列（如 ``("公司", "集团")``）

    Returns:
        截取后的文本

    Example:
        - ``"成都百利多特生物药业有限责任公司四川百利药业有限责任公司"``,
          ``("公司",)`` -> ``"成都百利多特生物药业有限责任公司"``
        - ``"北京同仁堂集团北京中药二厂"``, ``("集团", "公司")`` -> ``"北京同仁堂集团"``
        - ``"北京协和医院"``, ``("公司",)`` -> 不变（无标记）
    """
    if not text or not markers:
        return text

    found = _find_earliest_marker(text, markers)
    if found is None:
        return text

    index, marker = found
    first = text[: index + len(marker)]
    if first == text:
        return text
    return first


def clean_cn_pure_name(text: str | None) -> str:
    """纯中文申办方名称清洗统一入口.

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
    # 规则 1：按指定标记（默认「公司」）最先出现者截取前半段
    result = rule_take_first_company(result, markers=_CN_PURE_SPLIT_MARKERS)
    # endregion

    return result
