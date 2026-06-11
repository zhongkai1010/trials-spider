"""企业名称字段拆分工具.

本模块处理 CDE 等来源中“一个字段包含多个企业”的原始文本。

设计目标：
1. 尽量拆出真实企业，减少 ``企业A；企业B`` 被当成一个名称的情况。
2. 保护英文企业名，避免把 ``Alpine Immune Sciences，Inc.``、
   ``Novo Nordisk A/S``、``Merck & Co., Inc.`` 误拆。
3. 保留输入顺序并去重，方便事件时间线和企业名称汇总复用。

示例：
    >>> split_company_names("Roche Diagnostics GmbH；F. Hoffmann-La Roche Ltd;")
    ['Roche Diagnostics GmbH', 'F. Hoffmann-La Roche Ltd']

    >>> split_company_names("南京北恒生物科技有限公司，南京北恒生物医药有限公司")
    ['南京北恒生物科技有限公司', '南京北恒生物医药有限公司']

    >>> split_company_names("Alpine Immune Sciences，Inc.")
    ['Alpine Immune Sciences，Inc.']

    >>> split_company_names("广州医科大学附属市八医院(广州市第八人民医院、广州市肝病医院)")
    ['广州医科大学附属市八医院(广州市第八人民医院、广州市肝病医院)']
"""

from __future__ import annotations

import re

# 强分隔符：这些符号在 CDE 企业字段中通常表示多个企业的边界。
_STRONG_SPLIT_CHARS: set[str] = {";", "；", "、", "\n", "\r", "\t"}

# 中文逗号风险较高：英文公司名会使用全角逗号，所以只能在“像中文企业边界”时拆。
_CN_COMMA_SPLIT_CHARS: set[str] = {"，"}

# 只在括号外拆分，避免拆坏括号内的机构别名或说明文字。
_LEFT_BRACKETS: set[str] = {"(", "（", "[", "【", "{", "《", "“"}
_RIGHT_BRACKETS: set[str] = {")", "）", "]", "】", "}", "》", "”"}

# CDE 字段中的占位值或无效值，拆分后不写入企业名表。
_INVALID_VALUES: set[str] = {"", "-", "/", "无", "暂无", "N/A", "NA", "NULL", "NONE"}

# 一些来源字段会写成“原液生产企业：xxx；制剂生产企业：yyy”，拆分后需要去掉角色标签。
_ROLE_PREFIX_RE: re.Pattern[str] = re.compile(
    r"^(?:原液生产企业|制剂生产企业|包装企业|分包装企业|生产企业|受托生产企业|"
    r"上市许可持有人|持有人|注册申请人|申请企业|申请单位|企业)[:：]\s*"
)

# 判断中文逗号两侧是否像独立企业/机构名称；只作为逗号拆分保护条件，不做最终分类。
_ORG_KEYWORDS: tuple[str, ...] = (
    "公司",
    "集团",
    "药厂",
    "制药厂",
    "研究院",
    "研究所",
    "研究中心",
    "中心",
    "医院",
    "大学",
    "学院",
    "实验室",
    "药业",
    "制药",
    "生物",
    "医药",
    "科技",
    "企业",
    "厂",
)


def split_company_names(raw: str) -> list[str]:
    """拆分原始企业名称字段.

    Args:
        raw: 原始企业名称字段。可能是单个企业，也可能包含多个企业；
            常见格式包括：
            - ``企业A;企业B;``
            - ``企业A；企业B``
            - ``企业A、企业B``
            - ``企业A，企业B``（仅在安全时拆）
            - ``生产企业：企业A；制剂生产企业：企业B``

    Returns:
        去重后的企业名称列表。返回顺序与原始文本中首次出现顺序一致。

    注意：
        英文逗号 ``,``, 中文逗号 ``，`` 和斜杠 ``/`` 不能简单作为通用分隔符。
        例如 ``Merck & Co., Inc.``、``Alpine Immune Sciences，Inc.``、
        ``Novo Nordisk A/S`` 都应作为一个企业名保留。
    """
    if not raw:
        return []

    text = _normalize_company_text(raw)
    strong_parts = _split_text_outside_brackets(text, _STRONG_SPLIT_CHARS)

    seen: set[str] = set()
    result: list[str] = []
    for part in strong_parts:
        # 中文逗号只在两侧都像中文企业/机构名称时拆，避免英文公司名误拆。
        for raw_name in _split_cn_comma_if_safe(part):
            name = _clean_company_name(raw_name)
            if _is_invalid_company_name(name):
                continue
            if name in seen:
                continue
            seen.add(name)
            result.append(name)
    return result


def _normalize_company_text(raw: str) -> str:
    """统一原始文本中的空白字符.

    只压缩普通空白，不替换英文标点和斜杠，避免改变英文企业名含义。
    """
    text = str(raw).replace("\u3000", " ").replace("\xa0", " ")
    return re.sub(r"[ \f\v]+", " ", text).strip()


def _split_text_outside_brackets(text: str, delimiters: set[str]) -> list[str]:
    """按括号外分隔符拆分文本.

    Args:
        text: 待拆分文本。
        delimiters: 分隔符集合。

    Returns:
        拆分后的片段。括号内出现的分隔符会被保留在原片段中。

    示例：
        ``医院A(别名A、别名B);企业B`` 会拆成
        ``医院A(别名A、别名B)`` 和 ``企业B``，不会拆括号内顿号。
    """
    if not text:
        return []

    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in text:
        if ch in _LEFT_BRACKETS:
            depth += 1
            buf.append(ch)
            continue
        if ch in _RIGHT_BRACKETS:
            depth = max(0, depth - 1)
            buf.append(ch)
            continue
        if depth == 0 and ch in delimiters:
            parts.append("".join(buf))
            buf.clear()
            continue
        buf.append(ch)

    parts.append("".join(buf))
    return parts


def _split_cn_comma_if_safe(text: str) -> list[str]:
    """安全拆分中文逗号.

    中文逗号在 CDE 数据里有两类含义：
    - 中文企业边界：``企业A，企业B``，应该拆。
    - 英文公司名内部：``Alpine Immune Sciences，Inc.``，不应该拆。

    只有所有片段都包含中文，且看起来像企业/机构名称时，才按中文逗号拆分。
    """
    parts = _split_text_outside_brackets(text, _CN_COMMA_SPLIT_CHARS)
    if len(parts) <= 1:
        return parts

    cleaned = [_clean_company_name(part) for part in parts]
    candidates = [part for part in cleaned if part]
    if len(candidates) <= 1:
        return candidates

    if all(_looks_like_cn_company_piece(part) for part in candidates):
        return candidates
    return [text]


def _clean_company_name(raw: str) -> str:
    """清理拆分后单个企业名称片段.

    只处理首尾噪声和角色前缀，不修改名称内部的中英文标点。
    """
    name = str(raw or "").strip()
    name = name.strip("'\"`/\\|")
    name = name.strip()
    name = _ROLE_PREFIX_RE.sub("", name)
    return name.rstrip("；;，,、").strip()


def _is_invalid_company_name(name: str) -> bool:
    """判断片段是否为占位值或明显无效值."""
    value = (name or "").strip()
    if not value:
        return True
    upper_value = value.upper()
    if value in _INVALID_VALUES or upper_value in _INVALID_VALUES:
        return True
    if value.count("-") >= 2:
        return True
    if value.startswith(("不适用", "尚未确定", "未确定", "待定")):
        return True
    return False


def _looks_like_cn_company_piece(text: str) -> bool:
    """判断中文逗号一侧片段是否像一个独立企业/机构名称."""
    value = (text or "").strip()
    if not re.search(r"[\u4e00-\u9fff]", value):
        return False
    if _is_invalid_company_name(value):
        return False
    return any(keyword in value for keyword in _ORG_KEYWORDS)
