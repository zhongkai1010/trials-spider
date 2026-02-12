"""ENG_PURE 名称清洗辅助函数。

提供纯英文机构名称的清洗逻辑，供 workers/6_eng_pure_cleansing/task.py 调用。

注意：
- 目前先提供统一入口函数，暂时空实现（原样返回），便于后续逐步补充规则。
"""

from __future__ import annotations

import re


def truncate_before_hospital(text: str) -> str:
    """按单词 hospital 截断，取前缀并保留 hospital（大小写不敏感）。

    用途：
    - 数据中有时会出现 "xxx hospital ..." 的后缀描述；此规则用于保留 hospital 之前的主体部分。

    示例：
    - "pku hospital (pumch)" -> "pku hospital"
    - "Beijing Hospital East" -> "Beijing Hospital"
    - "hospital" -> "hospital"  (hospital 在开头，不截断)
    - "hospital east" -> "hospital east"  (hospital 在开头，不截断)
    - "nice hospitalier clinic" -> "nice hospitalier clinic"  (hospital 作为单词不匹配，不截断)
    - "National Cancer Hospital branch" -> "National Cancer Hospital branch"  (national 开头，不截断)

    Args:
        text: 输入字符串

    Returns:
        str: 截断后的字符串
    """
    s = text or ""
    if not s:
        return ""

    # 屏蔽 national 开头的字符串：不截断，原样返回
    # 说明：部分名称以 National 开头时，hospital 后面信息可能仍属于主体，不宜裁剪
    if re.match(r"(?i)national\b", s.lstrip()):
        return s

    # 仅匹配独立单词 "hospital"，避免误命中 "hospitalier" 等更长单词
    m = re.search(r"\bhospital\b", s, flags=re.IGNORECASE)
    if not m:
        return s

    # 排除 hospital 开头的字符串：不截断，原样返回
    if m.start() == 0:
        return s

    return s[: m.end()].rstrip()


def truncate_before_medical_center(text: str) -> str:
    """按关键词 "medical center" 截断，取前缀并保留该短语（大小写不敏感）。

    示例：
    - "UCSF Medical Center Department" -> "UCSF Medical Center"
    - "medical center" -> "medical center"

    Args:
        text: 输入字符串

    Returns:
        str: 截断后的字符串
    """
    s = text or ""
    if not s:
        return ""

    keyword = "medical center"
    lower = s.lower()
    idx = lower.find(keyword)
    if idx >= 0:
        return s[: idx + len(keyword)].rstrip()
    return s


def truncate_if_trailing_inc(text: str) -> str:
    """仅当文本以 " inc" 结尾时截断并取前缀（匹配要求包含前置空格，大小写不敏感）。

    规则：
    - 以最后一次出现的 " inc" 为准；
    - 只有当 " inc" 后面没有任何字符时才截断（如 "... inc"）；
    - 若 " inc" 后仍有字符，则不截断并返回原字符串（避免误伤如 "incorporatedc"）。

    示例：
    - "Acme inc" -> "Acme inc"
    - "ACME INC" -> "ACME INC"
    - "ibluewater clinical research group incorporatedc"
      -> "ibluewater clinical research group incorporatedc"

    Args:
        text: 输入字符串

    Returns:
        str: 截断后的字符串
    """
    s = (text or "").strip()
    if not s:
        return ""

    keyword = " inc"  # 注意：包含前置空格
    lower = s.lower()
    idx = lower.rfind(keyword)
    if idx >= 0 and idx + len(keyword) == len(s):
        # 保留 " inc" 本身（与 hospital / medical center 规则一致）
        return s[: idx + len(keyword)].rstrip()
    return s


def clean_eng_pure_name(text: str) -> str:
    """ENG_PURE 名称清洗统一入口。

    处理流程（按执行顺序）：
    1. 去除首尾空白
    2. 若包含 `hospital`，在首次出现处截断并保留 `hospital`
    3. 若包含 `medical center`，在首次出现处截断并保留该短语
    4. 若以 ` inc` 结尾，则截断去除该后缀（匹配要求包含前置空格）

    注意：
    - 当前阶段只做少量规则化截断，后续可在此函数中继续追加规则。

    Args:
        text: 输入的英文机构名称（通常为数据库中的 clean_name 字段）

    Returns:
        str: 清洗后的名称
    """
    # 1. 去除首尾空白
    s = (text or "").strip()
    # 2. 若包含 `hospital`，在首次出现处截断并保留 `hospital`
    s = truncate_before_hospital(s)
    # 3. 若包含 `medical center`，在首次出现处截断并保留该短语
    s = truncate_before_medical_center(s)
    # 4. 若以 ` inc` 结尾，则截断去除该后缀（匹配要求包含前置空格）
    s = truncate_if_trailing_inc(s)
    # 5. 去除首尾空白
    return s.strip()
