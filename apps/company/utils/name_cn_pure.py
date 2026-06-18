"""纯中文申办方名称清洗辅助函数.

提供纯中文企业/机构名称的规则化清洗逻辑，供 ``5_cn_pure_cleansing`` worker 调用。

基于 ``trials_company_event`` 表 ``category=cn_pure`` 约 9.2 万条 ``clean_name``
样本归纳规则，目标是从连写的集团/分公司/代表处全称中提取**单一主体公司名称**，
绝大多数常规公司名原样保留。

扩展方式：
- 每条清洗规则实现为一个独立函数：``rule_xxx(text: str) -> str``
- 在 ``clean_cn_pure_name`` 中按固定顺序显式调用，并在调用处写清规则说明
- 规则函数应保证：空输入返回 ``""``，非空输入返回处理后的字符串（不抛异常）

数据形态概览（normalize 后）:
    - 约 97% 单一 ``公司`` 主体，如 ``昆明中药厂有限公司`` → 原样保留
    - 约 0.5% 集团 + 制药厂/分公司连写，如 ``津药达仁堂集团股份有限公司达仁堂制药厂``
      → ``津药达仁堂集团股份有限公司``
    - 约 0.1% 双 ``公司`` 分支连写，如 ``黑龙江乌苏里江制药有限公司哈尔滨分公司``
      → ``黑龙江乌苏里江制药有限公司``
    - 极少数 ``株式会社`` 或重复公司名，如 ``印度太阳药业有限公司印度太阳药业有限公司上海代表处``
      → ``印度太阳药业有限公司``
    - 无 ``公司`` 的研究所/药科大学等（约 2%）→ 原样保留
"""

from __future__ import annotations

import re
from collections.abc import Sequence

# 按长度降序；同位置优先更长标记（``股份有限公司`` 优先于 ``公司``）
_CN_PURE_ENTITY_MARKERS: tuple[str, ...] = (
    "股份有限公司",
    "有限责任公司",
    "有限公司",
    "株式会社",
    "公司",
)

# 以「株式会社」开头且末尾为「地名+工厂」分支（如 ``富山工厂``）
_KABUSHIKI_LEADING_FACTORY_RE = re.compile(r"^株式会社(.+?)((?:.{1,6})工厂)$")


def _find_earliest_entity_marker(text: str, markers: Sequence[str]) -> tuple[int, str] | None:
    """在文本中查找最先出现的法人实体标记，同位置取更长标记.

    Args:
        text: 待搜索文本
        markers: 法人后缀标记序列（建议按长度降序传入）

    Returns:
        ``(起始下标, 匹配到的标记)``；无匹配时返回 ``None``

    Example:
        - ``"亚宝药业集团股份有限公司"`` -> ``(4, "股份有限公司")``
        - ``"中外制药株式会社"`` -> ``(4, "株式会社")``（不会误匹配 ``株式会``）
    """
    best_index: int | None = None
    best_marker: str | None = None

    for marker in markers:
        if not marker:
            continue
        index = text.find(marker)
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


def rule_strip_whitespace(text: str) -> str:
    """规则：去除首尾空白.

    Args:
        text: 当前名称文本

    Returns:
        去除首尾空白后的文本

    Example:
        - ``"  昆明中药厂有限公司  "`` -> ``"昆明中药厂有限公司"``
    """
    return text.strip()


def rule_take_first_company_entity(
    text: str,
    markers: Sequence[str] = _CN_PURE_ENTITY_MARKERS,
) -> str:
    """规则：按法人实体标记中最早出现者截取，保留前半段（含该标记）.

    用于集团+制药厂、母公司+分公司、双公司名连写等场景；
    仅含一个完整法人实体时截断后与原串相同，原样返回。

    Args:
        text: 当前名称文本
        markers: 法人实体标记序列（默认 ``股份有限公司`` / ``有限公司`` / ``株式会社`` 等）

    Returns:
        截取后的文本；无标记时原样返回

    Example:
        - ``"成都百利多特生物药业有限责任公司四川百利药业有限责任公司"``
          -> ``"成都百利多特生物药业有限责任公司"``
        - ``"津药达仁堂集团股份有限公司达仁堂制药厂"`` -> ``"津药达仁堂集团股份有限公司"``
        - ``"大庆雪龙石化技术开发有限公司医用氧气分公司"`` -> ``"大庆雪龙石化技术开发有限公司"``
        - ``"鼎株式会社神户工厂"`` -> ``"鼎株式会社"``（``株式会社`` 为完整标记，不会截成 ``株式会``）
        - ``"中国科学院上海药物研究所"`` -> 不变（无 ``公司`` 标记）
        - ``"昆明中药厂有限公司"`` -> 不变（仅一个法人实体）
    """
    if not text or not markers:
        return text

    found = _find_earliest_entity_marker(text, markers)
    if found is None:
        return text

    index, marker = found
    first = text[: index + len(marker)]
    if first == text:
        return text

    # 「株式会社」出现在开头时是日式公司名前缀，不能单独截成 ``株式会社`` 四字
    if marker == "株式会社" and index == 0:
        rest = text[len(marker) :]
        if _find_earliest_entity_marker(rest, markers) is None:
            return text

    return first


def rule_normalize_kabushiki_leading_entity(text: str) -> str:
    """规则：以「株式会社」开头的公司名，去掉末尾「地名+工厂」分支后缀.

    日式语序 ``株式会社富士药品富山工厂`` 中 ``株式会社`` 位于开头，
    不能按常规法人后缀在首处截断，需先去掉 ``富山工厂`` 等分支后再保留主体。

    Args:
        text: 当前名称文本

    Returns:
        去掉分支工厂后缀后的文本

    Example:
        - ``"株式会社富士药品富山工厂"`` -> ``"株式会社富士药品"``
        - ``"中外制药株式会社"`` -> 不变（``株式会社`` 在末尾）
        - ``"鼎株式会社神户工厂"`` -> 不变（非「株式会社」开头）
    """
    if not text.startswith("株式会社"):
        return text

    match = _KABUSHIKI_LEADING_FACTORY_RE.match(text)
    if match:
        return f"株式会社{match.group(1)}"

    for suffix in ("北京代表处", "上海代表处", "代表处"):
        if suffix in text:
            return text.split(suffix, 1)[0]
    return text


def rule_strip_duplicate_company_prefix(text: str) -> str:
    """规则：去掉紧接重复的公司主体前缀.

    源数据偶发同一段公司名连续出现两次（后接代表处等），保留首段。

    Args:
        text: 当前名称文本

    Returns:
        去重后的文本；无重复时原样返回

    Example:
        - ``"印度太阳药业有限公司印度太阳药业有限公司上海代表处"``
          -> ``"印度太阳药业有限公司"``
        - ``"昆明中药厂有限公司"`` -> 不变
    """
    if not text:
        return text

    for marker in _CN_PURE_ENTITY_MARKERS:
        idx = text.find(marker)
        if idx < 0:
            continue
        first = text[: idx + len(marker)]
        remainder = text[idx + len(marker) :]
        if remainder.startswith(first):
            return first
    return text


def rule_take_longest_segment_by_ideographic_period(text: str) -> str:
    """规则：含中文句号 ``。`` 时，按 ``。`` 拆段并取字符数最长的一段.

    ``cn_pure`` 样本中极少出现；兜底处理两家公司以句号连写的情况。

    Args:
        text: 当前名称文本

    Returns:
        最长片段；无 ``。`` 或有效段不足 2 段时原样返回

    Example:
        - ``"甲公司。乙有限责任公司"`` -> ``"乙有限责任公司"``（较长段）
        - ``"昆明中药厂有限公司"`` -> 不变
    """
    if not text:
        return ""
    if "。" not in text:
        return text

    parts = [part.strip() for part in text.split("。") if part.strip()]
    if len(parts) < 2:
        return text

    return max(parts, key=len)


def clean_cn_pure_name(text: str | None) -> str:
    """纯中文申办方名称清洗统一入口.

    处理顺序:
        1. 去首尾空白
        2. 句号分隔时取最长段
        3. 重复公司名前缀去重
        4. 「株式会社」开头日式公司名去分支工厂
        5. 按法人实体标记截取第一家主体

    Args:
        text: 待清洗的 clean_name（可能为 None 或仅空白）

    Returns:
        清洗后的名称；输入为空时返回空字符串

    Example:
        - ``"昆明中药厂有限公司"`` -> 不变
        - ``"津药达仁堂集团股份有限公司达仁堂制药厂"`` -> ``"津药达仁堂集团股份有限公司"``
        - ``"黑龙江乌苏里江制药有限公司哈尔滨分公司"`` -> ``"黑龙江乌苏里江制药有限公司"``
        - ``"印度太阳药业有限公司印度太阳药业有限公司上海代表处"`` -> ``"印度太阳药业有限公司"``
        - ``"株式会社富士药品富山工厂"`` -> ``"株式会社富士药品"``
        - ``"鼎株式会社神户工厂"`` -> ``"鼎株式会社"``
        - ``"中国科学院上海药物研究所"`` -> 不变
        - ``None`` -> ``""``
    """
    if not text:
        return ""

    # region 1. 初始化
    result = rule_strip_whitespace(text)
    if not result:
        return ""
    # endregion

    # region 2. 按序执行清洗规则（新增规则时在此追加调用与注释）
    # 规则 1：句号分隔时取最长段
    result = rule_take_longest_segment_by_ideographic_period(result)
    # 规则 2：重复公司名前缀去重
    result = rule_strip_duplicate_company_prefix(result)
    # 规则 3：「株式会社」开头日式公司名去分支工厂
    result = rule_normalize_kabushiki_leading_entity(result)
    # 规则 4：按法人实体标记截取第一家主体
    result = rule_take_first_company_entity(result)
    # endregion

    return result
