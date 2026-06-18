"""机构名称中英混合清洗（cn_eng_mixed worker 专用）。

对外仅暴露 ``clean_cn_eng_mixed_name``：按是否含汉字路由到中文 / 英文清洗模块。
"""

from __future__ import annotations

import re

from apps.institution.utils.name_cn_eng_mixed_cn import clean_cn_name
from apps.institution.utils.name_cn_eng_mixed_en import clean_en_name

_HAS_CHINESE_RE = re.compile(r"[\u4e00-\u9fff]")
_HAS_ENGLISH_RE = re.compile(r"[a-zA-Z]")


def clean_cn_eng_mixed_name(text: str | None) -> str:
    """中英混合机构名清洗统一入口。

    Args:
        text: 待清洗名称；``None`` 或仅空白时返回空串。

    Returns:
        清洗后的名称；未命中中文 / 英文路径时原样返回入参。
    """
    if text is None:
        return ""

    original = text
    working = original.strip()
    if not working:
        return ""

    has_chinese = _HAS_CHINESE_RE.search(working) is not None
    has_english = _HAS_ENGLISH_RE.search(working) is not None

    if has_chinese:
        return clean_cn_name(original, working)
    if has_english:
        return clean_en_name(original, working)
    return original
