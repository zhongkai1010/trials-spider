"""中英混合研究者名称清洗（cn_eng_mixed_cleansing worker 专用）。

对外仅暴露 ``clean_cn_eng_mixed_name``：按中文 / 英文路径抽取研究者姓名。

清洗策略概览:
- 含 CJK 汉字时走中文路径：去括号说明、去英文噪声、去学历/角色描述，只保留第一个中文姓名。
- 英文在前且中文名位于括号中时，优先抽取括号内中文名（如 ``john smith (张三)``）。
- 不含汉字时走英文路径：保留拉丁字母单词，去掉 Dr/Prof/PhD 等头衔与数字编号。

典型输入来源:
- ``5_normalize_name`` 已写入的 ``clean_name``（全半角、空白已初步规范）。
- 原始 ``name`` 在 ``clean_name`` 为空时作为兜底源文本。
"""

from __future__ import annotations

import re

from common.str_utils import collapse_whitespace, fullwidth_to_halfwidth, to_lowercase
from apps.investigator.utils.name import remove_trial_institution_terms

# 连续拉丁字母（用于判断是否存在英文片段、以及删除英文噪声）
_ASCII_LETTERS_RE = re.compile(r"[A-Za-z]+")
# 连续阿拉伯数字（编号、工号等，英文路径与中文路径均需剔除）
_ASCII_DIGITS_RE = re.compile(r"\d+")
# 圆括号 / 方括号及其中的说明文字（角色、附件引用、英文别名等）
_BRACKET_CONTENT_RE = re.compile(r"[\(\[][^\)\]]*[\)\]]")
# 是否含任一 CJK 汉字（含扩展区），用于分支中文 / 英文清洗路径
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U0002ebef]")
# 连续 CJK 片段，用于多人名拆分与「取第一个姓名」
_CJK_SEGMENT_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U0002ebef]+")
# 常见分隔符统一替换为空格，避免标点粘连影响分词
_PUNCT_TO_SPACE_RE = re.compile(r"[,;:/\\|，；：、。？！?！]+")
# 英文头衔 / 学位缩写，英文路径中按单词剔除
_EN_TITLE_WORDS = {
    "assoc",
    "dr",
    "fam",
    "md",
    "mbbs",
    "mbchb",
    "med",
    "mmed",
    "mrcpch",
    "ms",
    "ph",
    "phd",
    "prof",
    "professor",
}
# 中文非姓名描述词（学历、角色、协调身份等），按子串或空格分段删除
_DESCRIPTOR_MARKERS = (
    "博士研究生",
    "博士在读",
    "博士学位",
    "硕士学位",
    "学士学位",
    "本科学历",
    "医学博士",
    "医学硕士",
    "医学学士",
    "药学博士",
    "药学硕士",
    "药学学士",
    "理学硕士",
    "临床博士",
    "临床药理博士",
    "临床药理硕士",
    "内科学博士",
    "药剂学硕士",
    "老年医学博士",
    "中医学博士",
    "中药学博士",
    "免疫学博士",
    "副主任药师",
    "副主任医师",
    "主任医师",
    "主任药师",
    "主要研究者",
    "全国协调研究者",
    "总协调研究者",
    "中国总协调研究者",
    "组长单位项目负责人",
    "项目负责人",
    "总顾问",
    "见其他附件",
    "博士",
    "硕士",
    "学士",
    "本科",
    "学历",
    "学位",
)


def _has_cjk(text: str) -> bool:
    """判断文本是否包含 CJK 汉字。

    用于在 ``clean_cn_eng_mixed_name`` 入口处分流中文路径与英文路径。

    示例:
        - ``"张三"`` -> ``True``
        - ``"john smith"`` -> ``False``
        - ``"PI 张三"`` -> ``True``（含汉字即走中文路径）

    Args:
        text: 待检测字符串。

    Returns:
        含至少一个 CJK 汉字时为 ``True``，否则为 ``False``。
    """
    return _CJK_RE.search(text or "") is not None


def _normalize_base(text: str) -> str:
    """基础归一：全半角、大小写、括号形态、常见分隔符和空白。

    在分支清洗前统一字符形态，降低后续规则对全角/半角、大小写的敏感度。

    示例:
        - ``"Ｄｒ．张三"`` -> ``"dr 张三"``
        - ``"张三；李四"`` -> ``"张三 李四"``
        - ``"John（Smith）"`` -> ``"john (smith)"``

    Args:
        text: 原始名称字符串。

    Returns:
        归一化后的单行文本（多余空白已折叠）。
    """
    s = fullwidth_to_halfwidth(text or "")
    s = to_lowercase(s)
    s = s.replace("（", "(").replace("）", ")")
    s = s.replace("【", "[").replace("】", "]")
    s = _PUNCT_TO_SPACE_RE.sub(" ", s)
    return collapse_whitespace(s)


def _extract_bracketed_chinese_when_needed(text: str) -> str | None:
    """英文名在前、中文名在括号中时，优先取括号内中文姓名。

    仅当第一个括号之前**不含**汉字时才触发，避免 ``张三(john)`` 类「中文主名 +
    英文括号别名」被误当成英文主名。

    示例:
        - ``"john smith (张三)"`` -> ``"张三"``
        - ``"pi zhang (张三 博士)"`` -> ``"张三"``（括号内描述词会被剥离）
        - ``"张三(john)"`` -> ``None``（括号前有汉字，不走本规则）
        - ``"wang [see other]"`` -> ``None``（括号内无汉字）

    Args:
        text: 已完成 ``_normalize_base`` 的文本。

    Returns:
        抽取到的中文姓名；不满足条件或括号内无有效中文名时返回 ``None``。
    """
    first_bracket_index = min(
        [idx for idx in (text.find("("), text.find("[")) if idx >= 0],
        default=-1,
    )
    if first_bracket_index < 0:
        return None
    if _has_cjk(text[:first_bracket_index]):
        return None

    for match in _BRACKET_CONTENT_RE.finditer(text):
        content = match.group(0).strip("()[] ")
        if not _has_cjk(content):
            continue
        candidate = _strip_descriptive_terms(content)
        candidate = _keep_cjk_and_space(candidate)
        candidate = _take_first_cn_name(candidate)
        if candidate:
            return candidate
    return None


def _remove_bracket_content(text: str) -> str:
    """删除括号及其中说明；中文括号别名不作为最终姓名保留。

    括号内容通常承载角色、附件引用或次要别名，最终 ``clean_name`` 只保留主姓名片段。

    示例:
        - ``"张三(主要研究者)"`` -> ``"张三"``
        - ``"john [see attachment]"`` -> ``"john"``
        - ``"李四（pi）王五"`` -> ``"李四 王五"``

    Args:
        text: 待处理字符串。

    Returns:
        去除括号块及残留括号字符后的文本。
    """
    s = _BRACKET_CONTENT_RE.sub(" ", text or "")
    s = s.replace("(", " ").replace(")", " ")
    s = s.replace("[", " ").replace("]", " ")
    return collapse_whitespace(s)


def _remove_ascii_and_digits(text: str) -> str:
    """删除英文和数字噪声（中文路径专用）。

    中英混排字段里，英文多为 PI 缩写、机构代码或拼音残留，不应进入最终中文姓名。

    示例:
        - ``"张三 pi123"`` -> ``"张三"``
        - ``"zhang 三丰"`` -> ``"三丰"``（拉丁字母段被移除）
        - ``"王五 2024"`` -> ``"王五"``

    Args:
        text: 待处理字符串。

    Returns:
        仅保留非 ASCII 字母、非数字字符（主要为汉字与空格）的文本。
    """
    s = _ASCII_LETTERS_RE.sub(" ", text or "")
    s = _ASCII_DIGITS_RE.sub(" ", s)
    return collapse_whitespace(s)


def _strip_descriptive_terms(text: str) -> str:
    """删除学历、角色、专业等非姓名描述（子串级替换）。

    先调用 ``remove_trial_institution_terms`` 去掉试验机构相关词，再按
    ``_DESCRIPTOR_MARKERS`` 剔除常见学位与协调身份描述。

    示例:
        - ``"张三博士研究生"`` -> ``"张三"``
        - ``"李四主要研究者"`` -> ``"李四"``
        - ``"王五 某医院"`` -> 机构词由 ``remove_trial_institution_terms`` 处理

    Args:
        text: 待处理字符串。

    Returns:
        删除描述性词汇后的文本。
    """
    s = remove_trial_institution_terms(text or "")
    for marker in _DESCRIPTOR_MARKERS:
        s = s.replace(marker, " ")
    return collapse_whitespace(s)


def _drop_descriptor_segments(text: str) -> str:
    """按空格分段删除仍残留的学历 / 角色片段。

    与 ``_strip_descriptive_terms`` 互补：后者做子串替换，本函数处理被空格
    隔开、仍含描述词的独立片段（如 ``"张三 博士 李四"``）。

    示例:
        - ``"张三 博士"`` -> ``"张三"``
        - ``"李四 硕士 王五"`` -> ``"李四 王五"``
        - ``"赵六"`` -> ``"赵六"``（单段无变化）

    Args:
        text: 待处理字符串。

    Returns:
        去掉描述性分段后的文本；若全部被删则回退为原始分段拼接结果。
    """
    parts = [part for part in collapse_whitespace(text).split(" ") if part]
    if len(parts) <= 1:
        return collapse_whitespace(text)

    kept: list[str] = []
    for part in parts:
        if any(marker in part for marker in _DESCRIPTOR_MARKERS):
            continue
        kept.append(part)
    return collapse_whitespace(" ".join(kept or parts))


def _keep_cjk_and_space(text: str) -> str:
    """只保留汉字片段和空格，丢弃残留符号。

    经过去英文、去描述后，可能仍有 ``·``、``-``、``/`` 等符号粘连在姓名两侧，
    本函数确保输出仅含 CJK 与空白。

    示例:
        - ``"张三·pi"`` -> ``"张三"``
        - ``"张-三"`` -> ``"张 三"``
        - ``"李四，"`` -> ``"李四"``

    Args:
        text: 待处理字符串。

    Returns:
        仅含汉字与空格的文本。
    """
    chars: list[str] = []
    for ch in text or "":
        if ch.isspace() or _has_cjk(ch):
            chars.append(ch)
        else:
            chars.append(" ")
    return collapse_whitespace("".join(chars))


def _take_first_cn_name(text: str, *, join_segments: bool = False) -> str:
    """从文本中提取第一个中文姓名；单字间空格可合并为同一姓名。

    多人名场景（``张三 李四``、``张三/李四`` 归一后）默认只保留第一个研究者。
    当 ``join_segments=True`` 时（原文含英文字母，疑为拼音与汉字混排），将所有
    CJK 片段拼接为一个姓名。

    示例:
        - ``"张三 李四"`` -> ``"张三"``（取第一个二字名）
        - ``"张 三"`` -> ``"张三"``（单字间空格合并）
        - ``"张 三丰"`` -> ``"张"``（第二段为二字名，不合并）
        - ``"zhang三"`` 经去英文后 ``"三"``，``join_segments=True`` 时保留拼接结果

    Args:
        text: 仅含汉字与空格的候选文本。
        join_segments: 为 ``True`` 时拼接全部 CJK 片段，而非只取第一个。

    Returns:
        抽取到的中文姓名；无汉字时返回空串。
    """
    parts = _CJK_SEGMENT_RE.findall(text or "")
    if not parts:
        return ""
    if join_segments:
        return "".join(parts)
    if len(parts) == 1:
        return parts[0]
    if all(len(part) == 1 for part in parts):
        return "".join(parts)
    if len(parts) == 2 and (len(parts[0]) == 1 or len(parts[1]) == 1) and len("".join(parts)) <= 5:
        return "".join(parts)
    return parts[0]


def _clean_cn_name(text: str) -> str:
    """含中文文本清洗：去说明、去英文噪声，并抽取首个中文姓名。

    处理顺序:
    1. 尝试 ``_extract_bracketed_chinese_when_needed``（英文主名 + 括号中文名）。
    2. 否则去括号、去英文数字、去描述词、只保留 CJK，再取第一个姓名。

    示例:
        - ``"john smith (张三 博士)"`` -> ``"张三"``
        - ``"张三(主要研究者)"`` -> ``"张三"``
        - ``"李四 pi 硕士研究生"`` -> ``"李四"``
        - ``"王五 赵六 博士"`` -> ``"王五"``（多人名取第一个）

    Args:
        text: 已完成 ``_normalize_base`` 且含汉字的文本。

    Returns:
        清洗后的中文研究者名。
    """
    bracket_candidate = _extract_bracketed_chinese_when_needed(text)
    if bracket_candidate:
        return bracket_candidate

    # 原文含拉丁字母时，去英文后残留的 CJK 片段可能需要拼接（拼音+汉字混排）
    join_cjk_segments = _ASCII_LETTERS_RE.search(text) is not None
    s = _remove_bracket_content(text)
    s = _remove_ascii_and_digits(s)
    s = _strip_descriptive_terms(s)
    s = _drop_descriptor_segments(s)
    s = _keep_cjk_and_space(s)
    return _take_first_cn_name(s, join_segments=join_cjk_segments)


def _clean_en_name(text: str) -> str:
    """不含中文时保留英文研究者名，并去掉头衔、学历和编号。

    仅保留小写拉丁字母单词，剔除 ``_EN_TITLE_WORDS`` 中的头衔/学位缩写及数字。

    示例:
        - ``"dr john smith phd"`` -> ``"john smith"``
        - ``"professor mary jones md"`` -> ``"mary jones"``
        - ``"pi 12345"`` -> ``"pi"``（纯数字段被移除）

    Args:
        text: 已完成 ``_normalize_base`` 且不含汉字的文本。

    Returns:
        清洗后的英文研究者名（单词以空格分隔）。
    """
    s = _remove_bracket_content(text)
    s = _ASCII_DIGITS_RE.sub(" ", s)
    words = [word for word in re.findall(r"[a-z]+", s) if word not in _EN_TITLE_WORDS]
    return collapse_whitespace(" ".join(words))


def clean_cn_eng_mixed_name(text: str | None) -> str:
    """中英混合研究者名清洗统一入口。

    说明:
    - 供 ``6_cn_eng_mixed_cleansing`` worker 写回 ``clean_name`` 前调用。
    - 中文路径只保留第一个研究者；括号中的中文别名 / 说明不保留。
    - 英文在前且中文名位于括号中时，优先抽取括号内中文名。

    示例:
        - ``"John Smith (张三)"`` -> ``"张三"``
        - ``"张三(主要研究者)"`` -> ``"张三"``
        - ``"李四 PI 硕士研究生"`` -> ``"李四"``
        - ``"dr jane doe phd"`` -> ``"jane doe"``
        - ``None`` -> ``""``

    Args:
        text: 待清洗名称，通常为已规范化的 clean_name；``None`` 时返回空串。

    Returns:
        清洗后的研究者名。
    """
    if text is None:
        return ""

    s = _normalize_base(str(text))
    if not s:
        return ""
    if _has_cjk(s):
        return _clean_cn_name(s)
    return _clean_en_name(s)
