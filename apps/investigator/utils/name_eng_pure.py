"""纯英文研究者名称清洗（eng_pure_cleansing worker 专用）。

对外仅暴露 ``clean_eng_pure_name``。

注意:
- 当前为占位实现，便于后续逐步补充规则。
"""

from __future__ import annotations


def clean_eng_pure_name(text: str) -> str:
    """ENG_PURE 研究者名称清洗统一入口。

    说明:
    - 供 ``8_eng_pure_cleansing`` worker 调用。
    - 当前版本仅做 ``strip``，后续可在此补充英文姓名专用规则。

    Args:
        text: 待清洗名称，通常为数据库中的 clean_name 字段。

    Returns:
        清洗后的名称（当前版本为去除首尾空白后的原串）。
    """
    return (text or "").strip()
