"""研究者名称规范化（normalize_name worker 专用）。

对外仅暴露 ``normalize_name_row``：根据已有 ``clean_name`` 或原始 ``name`` 计算
规范化后的 ``clean_name`` 与 ``category``。
"""

from __future__ import annotations

from common.name_classify import classify_name
from common.name_normalize import normalize_name as _normalize_text


def _resolve_source_text(*, old_clean_name: str, name: str) -> str:
    """解析待规范化的源文本。

    Args:
        old_clean_name: 数据库中已有的 clean_name。
        name: 原始 name 字段。

    Returns:
        非空的 clean_name；若 clean_name 为空则回退为 name。
    """
    clean = (old_clean_name or "").strip()
    if clean:
        return clean
    return (name or "").strip()


def normalize_name_row(
    *,
    old_clean_name: str,
    name: str,
) -> tuple[str, str]:
    """研究者名称规范化统一入口。

    说明:
    - 供 ``5_normalize_name`` worker 逐行调用。
    - 先解析源文本，再调用 ``common.name_normalize.normalize_name`` 写 ``clean_name``，
      最后对 ``clean_name`` 调用 ``common.name_classify.classify_name`` 写 ``category``。

    示例:
        - ``old_clean_name="张三 导师", name="张三"`` -> ``("张三", "cn_pure")``

    Args:
        old_clean_name: 数据库中已有的 clean_name。
        name: 原始 name 字段。

    Returns:
        ``(new_clean_name, new_category)`` 二元组。
    """
    source = _resolve_source_text(old_clean_name=old_clean_name, name=name)
    new_clean_name = _normalize_text(source)
    return new_clean_name, classify_name(new_clean_name)
