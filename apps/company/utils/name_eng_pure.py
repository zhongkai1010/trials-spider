"""纯英文申办方名称清洗辅助函数.

提供纯英文企业/机构名称的规则化清洗逻辑，供 ``6_eng_pure_cleansing`` worker 调用。

基于 ``trials_company_event`` 表 ``category=eng_pure`` 约 9.2 千条 ``clean_name``
样本归纳规则，目标是从连写的多机构全称中提取**单一主体公司**并去掉法人后缀，
得到便于匹配的英文核心名称。

``eng_pure`` 经 ``normalize_name`` 后仅含拉丁字母与空白（无括号/数字），
因此不适用 ``cn_eng_mixed`` 的括号路径。

扩展方式：
- 每条清洗规则实现为一个独立函数：``rule_xxx(text: str) -> str``
- 在 ``clean_eng_pure_name`` 中按固定顺序显式调用，并在调用处写清规则说明
- 规则函数应保证：空输入返回 ``""``，非空输入返回处理后的字符串（不抛异常）

数据形态概览（normalize 后）:
    - 约 59% 含单一法人后缀，如 ``patheon inc`` → ``patheon``
    - 约 39% 多词无常见后缀，如 ``bsp pharmaceuticals s p a`` → ``bsp pharmaceuticals``
    - 约 3% 多机构连写，如 ``novartis … gmbh novartis … llc`` → 取首家主体再去后缀
    - 德式 ``gmbh co kg``、英式 ``private limited``、欧式 ``s p a`` / ``b v`` 等需完整匹配
"""

from __future__ import annotations

import re
from collections.abc import Sequence

# 首部编号列表：``1…2…`` 形态
_LEADING_NUMBERED_LIST_RE = re.compile(r"^\d+(.+?)\d")
# 多机构连写：在第一个「强」法人后缀处截断（词边界；``llc`` 不误伤 ``wellcome``）
_STRONG_LEGAL_SUFFIX_RE = re.compile(
    r"\b("
    r"private limited|unlimited company|"
    r"gmbh co kg|"
    r"investment co ltd|co ltd|pte ltd|"
    r"s p a|s r l|b v|n v|"
    r"co kg|"
    r"llc|ltd|limited|corporation|corp|gmbh|plc|"
    r"pharmaceuticals inc|pharmaceutical inc"
    r")\b",
    re.IGNORECASE,
)
_SUBSIDIARY_CLAUSE_RE = re.compile(
    r"\s+(?:a\s+)?(?:wholly\s+owned\s+)?subsidiary\s+of\s+",
    re.IGNORECASE,
)
_DIVISION_CLAUSE_RE = re.compile(
    r"\s+(?:a\s+)?division\s+of\s+",
    re.IGNORECASE,
)
_TRADING_AS_TAIL_RE = re.compile(r"\s+trading\s+as\s+.+$", re.IGNORECASE)
_AND_COMPANY_CONCAT_RE = re.compile(
    r"^(.+?\band company\b)\s+(?:[a-z]+\s+){1,8}(?:pharma|pharmaceutical|laborator|healthcare|biopharma|biotech)",
    re.IGNORECASE,
)

# 去掉法人后缀时按长度降序匹配（取最先出现者之前，不含后缀本身）
_ENG_LEGAL_SUFFIX_MARKERS: tuple[str, ...] = (
    " private limited",
    " gmbh co kg",
    " co. ltd",
    " co ltd",
    " pte. ltd",
    " pte ltd",
    " investment ltd",
    " pharmaceutical ltd",
    " pharmaceuticals ltd",
    " pharmaceuticals inc",
    " pharmaceutical inc",
    " s p a",
    " s r l",
    " b v",
    " n v",
    " a g",
    " co kg",
    " unlimited company",
    " llc",
    " inc",
    " gmbh",
    " limited",
    " corporation",
    " corp",
    " ltd",
    " plc",
    " ag",
    " sa",
    " nv",
    " oy",
    " ab",
)

# 末尾独立短令牌法人形式（``ge healthcare as`` 等；排除 ``trading as``）
_TRAILING_LEGAL_TOKEN_SUFFIXES: frozenset[str] = frozenset({"as", "ab", "oy", "ag", "nv", "sa"})


def _find_earliest_marker(
    text: str,
    markers: Sequence[str],
    *,
    case_insensitive: bool = False,
) -> tuple[int, str] | None:
    """在文本中查找最先出现的标记；同位置优先更长标记."""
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


def rule_strip_whitespace(text: str) -> str:
    """规则：去除首尾空白.

    Example:
        - ``"  patheon inc  "`` -> ``"patheon inc"``
    """
    return text.strip()


def rule_take_first_segment_between_leading_digits(text: str) -> str:
    """规则：首部为数字编号列表时，取第一个数字与第二个数字之间的片段.

    Example:
        - ``"1 msd ireland 2 merck sharp dohme llc"`` -> ``"msd ireland"``
        - ``"patheon inc"`` -> 不变
    """
    if not text:
        return ""

    match = _LEADING_NUMBERED_LIST_RE.match(text)
    if match is None:
        return text

    segment = match.group(1).strip()
    return segment if segment else text


def rule_truncate_at_subsidiary_clause(text: str) -> str:
    """规则：在 ``subsidiary of`` 说明前截断，保留被收购/被控股主体.

    Example:
        - ``"array biopharma inc a wholly owned subsidiary of pfizer inc"`` -> ``"array biopharma inc"``
        - ``"merck sharp dohme llc a subsidiary of merck co inc fisher clinical services inc"``
          -> ``"merck sharp dohme llc"``
    """
    if not text:
        return ""

    match = _SUBSIDIARY_CLAUSE_RE.search(text)
    if match is None:
        return text

    return text[: match.start()].rstrip()


def rule_truncate_at_division_clause(text: str) -> str:
    """规则：在 ``division of`` 说明前截断，保留分部/事业部主体.

    Example:
        - ``"janssen r d a division of janssen pharmaceutica nv fisher clinical services"``
          -> ``"janssen r d"``
        - ``"patheon inc"`` -> 不变
    """
    if not text:
        return ""

    match = _DIVISION_CLAUSE_RE.search(text)
    if match is None:
        return text

    return text[: match.start()].rstrip()


def rule_take_first_and_company_concat(text: str) -> str:
    """规则：``… and company`` 与第二家药厂名连写时，保留第一段.

    Example:
        - ``"eli lilly and company bsp pharmaceuticals s p a"`` -> ``"eli lilly and company"``
        - ``"eli lilly and company"`` -> 不变
    """
    if not text:
        return ""

    match = _AND_COMPANY_CONCAT_RE.match(text)
    if match is None:
        return text

    return match.group(1).strip()


def rule_take_through_first_legal_suffix(text: str) -> str:
    """规则：多机构连写时在第一个强法人后缀处截断（含后缀）.

    单机构名称仅有一个后缀时整串保留，交由后续去后缀规则处理。

    Example:
        - ``"novartis pharma produktions gmbh novartis pharmaceutical manufacturing llc"``
          -> ``"novartis pharma produktions gmbh"``
        - ``"boehringer ingelheim pharma gmbh co kg vetter pharma fertigung gmbh co kg"``
          -> ``"boehringer ingelheim pharma gmbh co kg"``
        - ``"patheon inc"`` -> 不变（仅一个后缀，截断后与原串相同则原样返回）
    """
    if not text:
        return ""

    matches = list(_STRONG_LEGAL_SUFFIX_RE.finditer(text))
    if not matches:
        return text
    if len(matches) == 1:
        truncated = text[: matches[0].end()].rstrip()
        return truncated if truncated != text else text

    first, second = matches[0], matches[1]
    between = text[first.end() : second.start()].strip()
    if len(between) <= 1:
        return text[: first.end()].rstrip()
    if len(between) >= 4:
        return text[: first.end()].rstrip()

    return text[: matches[-1].end()].rstrip()


def rule_take_prefix_before_second_legal_suffix(text: str) -> str:
    """规则：相邻双后缀（如 ``limited llc``）时保留第一个后缀.

    Example:
        - ``"amgen manufacturing limited llc"`` -> ``"amgen manufacturing limited"``
    """
    if not text:
        return text

    matches = list(_STRONG_LEGAL_SUFFIX_RE.finditer(text))
    if len(matches) < 2:
        return text

    between = text[matches[0].end() : matches[1].start()].strip()
    if len(between) <= 1:
        return text[: matches[0].end()].rstrip()
    return text


def rule_strip_trading_as_tail(text: str) -> str:
    """规则：去掉 ``trading as …`` 尾部说明.

    Example:
        - ``"glaxo operations uk limited trading as glaxo wellcome operations"``
          -> ``"glaxo operations uk limited"``
    """
    if not text:
        return ""
    return _TRADING_AS_TAIL_RE.sub("", text).strip()


def rule_strip_trailing_legal_suffix_markers(
    text: str,
    markers: Sequence[str] = _ENG_LEGAL_SUFFIX_MARKERS,
) -> str:
    """规则：按法人后缀标记截取之前片段（不含后缀），不区分大小写.

    长标记优先（``private limited`` 先于 ``limited``，``gmbh co kg`` 先于 ``gmbh``）。

    Example:
        - ``"patheon inc"`` -> ``"patheon"``
        - ``"zhuhai united laboratories co ltd"`` -> ``"zhuhai united laboratories"``
        - ``"bayer weimar gmbh co kg"`` -> ``"bayer weimar"``
        - ``"msn laboratories private limited"`` -> ``"msn laboratories"``
        - ``"bsp pharmaceuticals s p a"`` -> ``"bsp pharmaceuticals"``
        - ``"pfizer"`` -> 不变
    """
    if not text or not markers:
        return text

    found = _find_earliest_marker(text, markers, case_insensitive=True)
    if found is None:
        return text

    index, _marker = found
    result = text[:index].rstrip()
    return result if result else text


def rule_strip_trailing_legal_token_suffix(text: str) -> str:
    """规则：去掉末尾独立短令牌法人形式（如丹麦 ``as``、瑞典 ``ab``）.

    Example:
        - ``"ge healthcare as"`` -> ``"ge healthcare"``
        - ``"swissco services ag"`` -> ``"swissco services"``
        - ``"glaxo trading as wellcome"`` -> 不变（非末尾独立 ``as``）
    """
    if not text:
        return ""

    parts = text.split()
    if len(parts) < 2:
        return text

    last = parts[-1].lower()
    if last not in _TRAILING_LEGAL_TOKEN_SUFFIXES:
        return text
    if last == "as" and len(parts) >= 2 and parts[-2].lower() == "trading":
        return text

    return " ".join(parts[:-1])


def clean_eng_pure_name(text: str | None) -> str:
    """纯英文申办方名称清洗统一入口.

    处理顺序:
        1. 去首尾空白
        2. 编号列表取第一家
        3. 去掉 subsidiary / division 从属说明
        4. ``and company`` 与第二家药厂连写时取首段
        5. 多机构时在第一个强法人后缀处截断
        6. 去掉 ``trading as`` 尾部
        7. 按法人后缀标记去掉尾部法律形式
        8. 去掉末尾 ``as`` / ``ab`` 等短令牌法人形式

    Args:
        text: 待清洗的 clean_name（可能为 None 或仅空白）

    Returns:
        清洗后的名称；输入为空时返回空字符串

    Example:
        - ``"patheon inc"`` -> ``"patheon"``
        - ``"zhuhai united laboratories co ltd"`` -> ``"zhuhai united laboratories"``
        - ``"bayer weimar gmbh co kg"`` -> ``"bayer weimar"``
        - ``"bsp pharmaceuticals s p a"`` -> ``"bsp pharmaceuticals"``
        - ``"eli lilly and company bsp pharmaceuticals s p a"`` -> ``"eli lilly and company"``
        - ``"novartis pharma produktions gmbh novartis pharmaceutical manufacturing llc"``
          -> ``"novartis pharma produktions"``
        - ``"ge healthcare as"`` -> ``"ge healthcare"``
        - ``None`` -> ``""``
    """
    if not text:
        return ""

    # region 1. 初始化
    result = rule_strip_whitespace(text)
    if not result:
        return ""
    # endregion

    # region 2. 多机构 / 从属说明截断
    # 编号列表取第一家
    result = rule_take_first_segment_between_leading_digits(result)
    # subsidiary of 说明前截断
    result = rule_truncate_at_subsidiary_clause(result)
    # division of 说明前截断
    result = rule_truncate_at_division_clause(result)
    # and company 与第二家药厂连写
    result = rule_take_first_and_company_concat(result)
    # 多机构：第一个强法人后缀
    result = rule_take_through_first_legal_suffix(result)
    # 相邻 limited llc 等
    result = rule_take_prefix_before_second_legal_suffix(result)
    # trading as 尾部
    result = rule_strip_trading_as_tail(result)
    # endregion

    # region 3. 去掉法人后缀，得到核心英文名
    result = rule_strip_trailing_legal_suffix_markers(result)
    result = rule_strip_trailing_legal_token_suffix(result)
    # endregion

    return result
