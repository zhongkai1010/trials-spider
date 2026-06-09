"""
名称处理工具模块

提供机构名称的规范化、分类等非数据库操作功能。
"""

from typing import Optional


def _entry_key(name: str, raw_clean_name: str) -> tuple[str, str]:
    return (name, raw_clean_name)


def _norm_str_or_none(value: object) -> Optional[str]:
    s = str(value or "").strip()
    return s or None


def build_standard_index_for_cn_match(
    standard_list: list[dict[str, object]],
) -> dict[str, dict[str, object]]:
    """由 raw_clean_name 构建去重索引（同键保留首条），供线程只读查找。"""
    standard_index: dict[str, dict[str, object]] = {}
    for item in standard_list:
        raw = str(item.get("raw_clean_name") or "").strip()
        if not raw or raw in standard_index:
            continue
        standard_index[raw] = dict(item)
    return standard_index
