"""
名称处理工具模块

提供机构名称的规范化、分类等非数据库操作功能。
"""

from typing import Optional


def entry_key(name: str, raw_clean_name: str) -> tuple[str, str]:
    """构建索引键（名称 + 原始清洗名）。"""
    return (name, raw_clean_name)


def norm_str_or_none(value: object) -> Optional[str]:
    """将值规范化为字符串，空串返回 None。"""
    s = str(value or "").strip()
    return s or None


def build_standard_index_for_cn_match(
    standard_list: list[dict[str, object]],
) -> dict[str, dict[str, object]]:
    """由 raw_clean_name 构建去重索引（同键保留首条），供线程只读查找。

    ``standard_list`` 是 ``fetch_all_for_cn_match()`` 按 aliases 平铺后的列表：
    标准机构 A 的 aliases = ["协和医院", "PUMCH"] 会产生 2 条记录，每条 raw_clean_name
    分别为 "协和医院"、"PUMCH"，其余字段 (uid, clean_name, province, ...) 完全相同。

    输入示例::

        [
            {"uid": "a1", "clean_name": "北京协和医院", "raw_clean_name": "协和医院", "province": "北京市", ...},
            {"uid": "a1", "clean_name": "北京协和医院", "raw_clean_name": "PUMCH", "province": "北京市", ...},
            {"uid": "b2", "clean_name": "上海中山医院", "raw_clean_name": "中山医院", "province": "上海市", ...},
        ]

    输出示例::

        {
            "协和医院": {"uid": "a1", "clean_name": "北京协和医院", "province": "北京市", ...},
            "PUMCH":    {"uid": "a1", "clean_name": "北京协和医院", "province": "北京市", ...},
            "中山医院":  {"uid": "b2", "clean_name": "上海中山医院", "province": "上海市", ...},
        }

    匹配时 O(1) 查找：候选 clean_name="协和医院" → index["协和医院"] → 命中标准机构。

    Args:
        standard_list: aliases 平铺后的标准机构记录列表，每条含 raw_clean_name。

    Returns:
        {raw_clean_name: 机构字段 dict} 的哈希索引，同键保留首条记录。
    """
    standard_index: dict[str, dict[str, object]] = {}
    for item in standard_list:
        raw = str(item.get("raw_clean_name") or "").strip()
        if not raw or raw in standard_index:
            continue
        standard_index[raw] = dict(item)
    return standard_index
