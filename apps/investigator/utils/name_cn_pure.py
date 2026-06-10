"""纯中文研究者名称清洗（cn_pure_cleansing worker 专用）。

对外暴露:
- ``clean_cn_pure_name``：步骤 3 规范化
- ``strip_cn_pure_name``：步骤 5 清除杂符号
- ``split_cn_pure_name``：步骤 4 按分隔符拆分
- ``CleanNameSplitSpec`` / ``CN_PURE_CLEAN_NAME_SPLIT_SPECS``：拆分轮次配置
"""

from __future__ import annotations

import re
from typing import NamedTuple

from common.str_utils import collapse_whitespace, fullwidth_to_halfwidth
from utils.name import remove_trial_institution_terms

_CLEAN_NAME_SPECIAL_SYMBOLS_RE = re.compile(
    r"[\u003f\uff1f\u003a\uff1a\u003b\uff1b\u0022\u201c\u201d\u301d\u301e\uff02"
    r"\u0027\u2018\u2019\uff07\u201b\u2460-\u2473\u24ea]"
)


class CleanNameSplitSpec(NamedTuple):
    """单轮 clean_name 拆分配置。

    Attributes:
        separator: 归一化后用于 split 的半角分隔符。
        separator_aliases: 需先替换为 separator 的别名（如全角符号）。
        log_label: 日志中的分隔符名称（简体中文）。
    """

    separator: str
    separator_aliases: tuple[str, ...]
    log_label: str


CN_PURE_CLEAN_NAME_SPLIT_SPECS: tuple[CleanNameSplitSpec, ...] = (
    CleanNameSplitSpec("/", ("／",), "斜杠"),
    CleanNameSplitSpec(";", ("；",), "分号"),
    CleanNameSplitSpec("&", ("＆",), "与符"),
    CleanNameSplitSpec("、", ("、",), "顿号"),
    CleanNameSplitSpec(" ", (" ",), "空格"),
    CleanNameSplitSpec("\\", ("＼",), "反斜杠"),
)


def _remove_space_between_single_cn_chars(text: str) -> str:
    """若仅有一个空格且两侧都是单个汉字，则去掉该空格。

    示例:
        - ``"张 三"`` -> ``"张三"``
        - ``"张 三丰"`` -> ``"张 三丰"``（两侧不都是单字，不处理）

    Args:
        text: 输入字符串。

    Returns:
        处理后的字符串。
    """
    s = (text or "").strip()
    if s.count(" ") != 1:
        return s
    if re.fullmatch(r"[\u4e00-\u9fff] [\u4e00-\u9fff]", s):
        return s.replace(" ", "")
    return s


def _strip_special_symbols(text: str) -> str:
    """去掉问号、冒号、引号、带圈数字等杂符号。

    Args:
        text: 输入字符串。

    Returns:
        删除杂符号后的字符串。
    """
    if not text:
        return ""
    return _CLEAN_NAME_SPECIAL_SYMBOLS_RE.sub("", text)


def _normalize_split_separator(
    clean_name: str,
    *,
    separator: str,
    separator_aliases: tuple[str, ...],
) -> str:
    """将全角等别名归一为半角分隔符。

    Args:
        clean_name: 待拆分的 clean_name。
        separator: 目标半角分隔符。
        separator_aliases: 需替换为 separator 的别名集合。

    Returns:
        分隔符归一化后的字符串。
    """
    normalized = clean_name
    for alias in separator_aliases:
        normalized = normalized.replace(alias, separator)
    return normalized


def clean_cn_pure_name(source: str) -> str:
    """纯中文研究者名清洗统一入口（步骤 3 规范化）。

    说明:
    - 供 ``7_cn_pure_cleansing`` worker 在步骤 3 写回 ``clean_name`` 前调用。
    - 处理顺序：全半角归一 → 合并空白 → 单字间空格合并 → 去噪声词
      → 逗号/分号截断 → 去掉首尾斜杠。

    示例:
        - ``"张三，李四"`` -> ``"张三"``
        - ``"张 三"`` -> ``"张三"``

    Args:
        source: 待清洗名称；优先取已有 clean_name，否则为原始 name。

    Returns:
        规范化后的 clean_name。
    """
    s = fullwidth_to_halfwidth(source or "")
    s = collapse_whitespace(s)
    s = _remove_space_between_single_cn_chars(s)
    s = remove_trial_institution_terms(s)
    s = s.replace("; ", ";")
    s = s.split(",", 1)[0]
    s = s.split("，", 1)[0]
    s = s.strip(";；")
    s = collapse_whitespace(s)
    return s.strip("/\\")


def strip_cn_pure_name(raw_clean: str) -> str:
    """清除杂符号并合并空白（步骤 5）。

    说明:
    - 去掉问号、冒号、引号、带圈数字等符号后，再合并连续空白。

    示例:
        - ``"张?三：①"`` -> ``"张三"``

    Args:
        raw_clean: 数据库中的 clean_name。

    Returns:
        清除杂符号后的 clean_name。
    """
    s = _strip_special_symbols(raw_clean)
    return collapse_whitespace(s)


def split_cn_pure_name(
    clean_name: str,
    *,
    separator: str,
    separator_aliases: tuple[str, ...],
) -> list[str] | None:
    """按分隔符拆分 clean_name（步骤 4）。

    说明:
    - 先将全角别名归一为半角分隔符，再按分隔符拆分。
    - 不含分隔符、或拆分后仍只有一段时返回 ``None``，由 worker 跳过。

    示例:
        - ``"张三/李四", separator="/"`` -> ``["张三", "李四"]``
        - ``"张三"`` -> ``None``

    Args:
        clean_name: 待拆分的 clean_name。
        separator: 目标半角分隔符。
        separator_aliases: 需替换为 separator 的别名集合。

    Returns:
        拆分后的非空分段列表；无法拆成多段时返回 ``None``。
    """
    normalized = _normalize_split_separator(
        clean_name,
        separator=separator,
        separator_aliases=separator_aliases,
    )
    if separator not in normalized:
        return None
    segments = [part.strip() for part in normalized.split(separator) if part.strip()]
    if len(segments) <= 1:
        return None
    return segments
