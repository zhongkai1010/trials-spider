"""纯中文研究者名称清洗（cn_pure_cleansing worker 专用）。

对外暴露:
- ``clean_cn_pure_name``：步骤 3 规范化
- ``strip_cn_pure_name``：步骤 5 清除杂符号
- ``split_cn_pure_name``：步骤 4 按分隔符拆分
- ``CleanNameSplitSpec`` / ``CN_PURE_CLEAN_NAME_SPLIT_SPECS``：拆分轮次配置

清洗策略概览:
- 步骤 3：繁简/全半角归一 → 去括号说明 → 多人名取第一个 → 去学历职称 → 剔机构/占位。
- 步骤 4：按 ``/``、``;``、``&``、顿号、空格等轮次拆分并 upsert 分段。
- 步骤 5：在步骤 3 基础上再清除问号、引号、带圈数字等残留杂符号。
"""

from __future__ import annotations

import re
from typing import NamedTuple

from common.str_utils import collapse_whitespace, fullwidth_to_halfwidth, traditional_to_simplified
from apps.investigator.utils.name import remove_trial_institution_terms

_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U0002ebef]")
_CJK_OR_SPACE_RE = re.compile(r"[^\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U0002ebef\s]")
_BRACKET_CONTENT_RE = re.compile(r"[\(\[][^\)\]]*[\)\]]")
_CLEAN_NAME_SPECIAL_SYMBOLS_RE = re.compile(
    r"[\u003a\uff1a\u0022\u201c\u201d\u301d\u301e\uff02"
    r"\u0027\u2018\u2019\uff07\u201b\u2460-\u2473\u24ea\ue000-\uf8ff]"
)
_HARD_SEPARATOR_RE = re.compile(r"[/\\;,，；、&|?？]+")
_CONNECTOR_RE = re.compile(r"^(.{2,4})[和及与](.{2,4})$")
_INVALID_NAME_VALUES = {
    "",
    "无",
    "暂无",
    "未知",
    "不详",
    "无无",
    "无研究者",
    "无主要研究者",
    "本试验无主要研究者",
    "本试验没有主要研究者",
}
_INSTITUTION_MARKERS = (
    "临床试验机构",
    "药物临床试验机构",
    "附属",
    "医院",
    "研究所",
    "卫生中心",
    "医学院",
    "大学",
)
_DESCRIPTOR_TERMS = (
    "流行病与卫生统计学",
    "传染病和流行病学",
    "中西医结合临床",
    "临床药理学",
    "临床药理",
    "工商管理",
    "卫生统计学",
    "副主任医师",
    "副主任药师",
    "主任医师",
    "主任药师",
    "副研究员",
    "研究员",
    "副教授",
    "教授",
    "医学博士",
    "医学硕士",
    "医学学士",
    "药理学博士",
    "药学博士",
    "药学硕士",
    "药学学士",
    "理学博士",
    "理学硕士",
    "博士研究生",
    "博士学位",
    "硕士学位",
    "学士学位",
    "博士在读",
    "骨科",
    "药理学",
    "内科学",
    "医学",
    "药学",
    "博士",
    "硕士",
    "学士",
    "本科",
    "学历",
    "学位",
    "主任",
    "副院长",
)


class CleanNameSplitSpec(NamedTuple):
    """单轮 clean_name 拆分配置。

    Attributes:
        separator: 归一化后用于 split 的半角分隔符。
        separator_aliases: 需先替换为 separator 的别名（如全角符号）。
        log_label: 日志中的分隔符名称（简体中文）。

    示例:
        - ``CleanNameSplitSpec("/", ("／",), "斜杠")``：将 ``张三／李四`` 按斜杠拆为两段。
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


def _normalize_base(text: str) -> str:
    """基础归一：繁简、全半角、括号和空白。

    示例:
        - ``"張三"`` -> ``"张三"``（繁转简）
        - ``"张三（主任）"`` -> ``"张三(主任)"``（括号半角化）
        - ``"张三·李四"`` -> ``"张三 李四"``

    Args:
        text: 原始字符串。

    Returns:
        归一化后的单行文本。
    """
    s = traditional_to_simplified(text or "")
    s = fullwidth_to_halfwidth(s)
    s = s.replace("（", "(").replace("）", ")")
    s = s.replace("【", "[").replace("】", "]")
    s = s.replace("·", " ").replace("•", " ").replace(".", " ")
    s = _CLEAN_NAME_SPECIAL_SYMBOLS_RE.sub(" ", s)
    return collapse_whitespace(s)


def _remove_bracket_content(text: str) -> str:
    """删除括号及其中说明。

    示例:
        - ``"张三(主要研究者)"`` -> ``"张三"``
        - ``"李四[见附件]"`` -> ``"李四"``

    Args:
        text: 待处理字符串。

    Returns:
        去除括号块及残留括号字符后的文本。
    """
    s = _BRACKET_CONTENT_RE.sub(" ", text or "")
    s = s.replace("(", " ").replace(")", " ")
    s = s.replace("[", " ").replace("]", " ")
    return collapse_whitespace(s)


def _is_invalid_name(text: str) -> bool:
    """判断是否为无研究者或空占位文本。

    示例:
        - ``"无"`` -> ``True``
        - ``"暂无"`` -> ``True``
        - ``"张三"`` -> ``False``

    Args:
        text: 待检测字符串。

    Returns:
        属于无效占位时为 ``True``。
    """
    s = collapse_whitespace(text).replace(" ", "")
    return s in _INVALID_NAME_VALUES


def _is_institution_like(text: str) -> bool:
    """识别误入研究者表的机构名；短姓名如「晏大学」不处理。

    仅当去空格后长度大于 4 且含机构关键词时判定为机构名。

    示例:
        - ``"北京协和医院"`` -> ``True``
        - ``"晏大学"`` -> ``False``（长度 ≤ 4，可能是真实姓名）
        - ``"张三"`` -> ``False``

    Args:
        text: 待检测字符串。

    Returns:
        疑似机构名时为 ``True``。
    """
    s = (text or "").replace(" ", "")
    if len(s) <= 4:
        return False
    return any(marker in s for marker in _INSTITUTION_MARKERS)


def _strip_descriptors(text: str) -> str:
    """删除学历、职称、专业等非姓名描述。

    示例:
        - ``"张三主任医师"`` -> ``"张三"``
        - ``"李四博士研究生"`` -> ``"李四"``
        - ``"王五临床试验机构"`` -> 机构词由 ``remove_trial_institution_terms`` 处理

    Args:
        text: 待处理字符串。

    Returns:
        删除描述性词汇后的文本。
    """
    s = text or ""
    for term in _DESCRIPTOR_TERMS:
        s = s.replace(term, " ")
    s = remove_trial_institution_terms(s)
    return collapse_whitespace(s)


def _take_first_by_separator(text: str) -> str:
    """按明确分隔符取第一个研究者片段。

    示例:
        - ``"张三/李四"`` -> ``"张三"``
        - ``"王五；赵六"`` -> ``"王五"``
        - ``"张三"`` -> ``"张三"``（无分隔符）

    Args:
        text: 待处理字符串。

    Returns:
        第一个非空分段；无有效分段时返回空串。
    """
    parts = [part.strip() for part in _HARD_SEPARATOR_RE.split(text or "") if part.strip()]
    if not parts:
        return ""
    return parts[0]


def _take_first_by_connector(text: str) -> str:
    """处理「张三和李四」类多人名，避免误伤「陈可和」等真实姓名。

    仅当整段匹配 ``^(.{2,4})[和及与](.{2,4})$`` 且两侧均 ≥ 2 字时取左侧。

    示例:
        - ``"张三和李四"`` -> ``"张三"``
        - ``"陈可和"`` -> ``"陈可和"``（不满足两侧各 2–4 字模式）
        - ``"王五及赵六"`` -> ``"王五"``

    Args:
        text: 待处理字符串。

    Returns:
        取左侧姓名或原文本。
    """
    s = (text or "").replace(" ", "")
    match = _CONNECTOR_RE.fullmatch(s)
    if match is None:
        return text
    left, right = match.groups()
    if len(left) < 2 or len(right) < 2:
        return text
    return left


def _keep_cjk_and_space(text: str) -> str:
    """只保留汉字和空白。

    示例:
        - ``"张三pi"`` -> ``"张三"``
        - ``"张-三"`` -> ``"张 三"``

    Args:
        text: 待处理字符串。

    Returns:
        仅含 CJK 与空白的文本。
    """
    return collapse_whitespace(_CJK_OR_SPACE_RE.sub(" ", text or ""))


def _resolve_space_separated_name(text: str) -> str:
    """空格可能是名内空格，也可能是多人分隔；按姓名长度保守处理。

    示例:
        - ``"张 三"`` -> ``"张三"``（各为单字，合并）
        - ``"张三 李四"`` -> ``"张三"``（取第一个）
        - ``"张 三丰"`` -> ``"张三丰"``（单字名 + 二字名，总长 ≤ 3）

    Args:
        text: 仅含汉字与空白的候选文本。

    Returns:
        解析后的中文姓名。
    """
    parts = [part for part in collapse_whitespace(text).split(" ") if part]
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0]
    joined = "".join(parts)
    if all(len(part) == 1 for part in parts):
        return joined
    if len(parts) == 2 and len(joined) <= 3 and len(parts[0]) == 1:
        return joined
    return parts[0]


def _finalize_cn_name(text: str, *, removed_descriptor: bool = False) -> str:
    """最终只保留清晰中文姓名；单姓加职称的记录清为空。

    示例:
        - ``"张三"`` -> ``"张三"``
        - ``"无"`` -> ``""``
        - ``"北京协和医院"`` -> ``""``
        - 剥离职称后仅剩单字 ``"张"`` -> ``""``

    Args:
        text: 经前述步骤处理后的候选文本。
        removed_descriptor: 是否已删除过学历/职称描述；为 ``True`` 时单字结果视为无效。

    Returns:
        最终 clean_name；无效时返回空串。
    """
    s = _keep_cjk_and_space(text)
    s = _resolve_space_separated_name(s)
    if not s:
        return ""
    if removed_descriptor and len(s) == 1:
        return ""
    if _is_invalid_name(s) or _is_institution_like(s):
        return ""
    return s


def clean_cn_pure_name(source: str) -> str:
    """纯中文研究者名清洗统一入口（步骤 3 规范化）。

    说明:
    - 供 ``7_cn_pure_cleansing`` worker 在步骤 3 写回 ``clean_name`` 前调用。
    - 处理顺序：繁简 / 全半角归一 → 删除括号说明 → 明确多人分隔取首个
      → 删除学历职称 → 清理机构和无效占位。

    示例:
        - ``"张三(主要研究者)"`` -> ``"张三"``
        - ``"李四/王五"`` -> ``"李四"``
        - ``"赵六和李七"`` -> ``"赵六"``
        - ``"周八主任医师"`` -> ``"周八"``
        - ``"张 三"`` -> ``"张三"``
        - ``"无"`` / ``"北京协和医院"`` -> ``""``
        - ``"教授张"`` -> ``""``（去职称后仅剩单字）

    Args:
        source: 待清洗名称；优先取已有 clean_name，否则为原始 name。

    Returns:
        规范化后的 clean_name；无法得到有效研究者名时返回空串。
    """
    s = _normalize_base(source or "")
    if not s or _is_invalid_name(s):
        return ""

    s = _remove_bracket_content(s)
    s = _take_first_by_separator(s)
    s = _take_first_by_connector(s)
    if not s or _is_invalid_name(s):
        return ""

    before_descriptor = s
    s = _strip_descriptors(s)
    removed_descriptor = s != before_descriptor
    return _finalize_cn_name(s, removed_descriptor=removed_descriptor)


def strip_cn_pure_name(raw_clean: str) -> str:
    """清除杂符号并合并空白（步骤 5）。

    在步骤 3 结果基础上再次归一并去描述词，用于清除问号、引号、
    带圈数字等步骤 3 可能残留的杂符号。

    示例:
        - ``"张三？"`` -> ``"张三"``
        - ``"李四："`` -> ``"李四"``
        - ``"王五①"`` -> ``"王五"``

    Args:
        raw_clean: 数据库中的 clean_name。

    Returns:
        清除杂符号后的 clean_name。
    """
    s = _normalize_base(raw_clean or "")
    s = _remove_bracket_content(s)
    s = _strip_descriptors(s)
    return _finalize_cn_name(s)


def _normalize_split_separator(
    clean_name: str,
    *,
    separator: str,
    separator_aliases: tuple[str, ...],
) -> str:
    """将全角等别名归一为半角分隔符。

    示例:
        - ``"张三／李四"`` + separator ``"/"`` + aliases ``("／",)`` -> ``"张三/李四"``

    Args:
        clean_name: 待拆分文本。
        separator: 目标半角分隔符。
        separator_aliases: 需替换为 separator 的别名集合。

    Returns:
        分隔符归一后的文本。
    """
    normalized = clean_name
    for alias in separator_aliases:
        normalized = normalized.replace(alias, separator)
    return normalized


def split_cn_pure_name(
    clean_name: str,
    *,
    separator: str,
    separator_aliases: tuple[str, ...],
) -> list[str] | None:
    """按分隔符拆分 clean_name（步骤 4）。

    各分段会再经 ``clean_cn_pure_name`` 规范化；仅当拆出 ≥ 2 个有效姓名时返回列表。

    示例:
        - ``"张三/李四"`` + separator ``"/"`` -> ``["张三", "李四"]``
        - ``"王五；赵六；孙七"`` + separator ``";"`` -> ``["王五", "赵六", "孙七"]``
        - ``"张三"`` -> ``None``（无法拆成多段）
        - ``"张三/"`` -> ``None``（仅一段有效姓名）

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
    segments = [clean_cn_pure_name(part) for part in normalized.split(separator)]
    segments = [part for part in segments if part]
    if len(segments) <= 1:
        return None
    return segments
