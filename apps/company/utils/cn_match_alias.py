"""申办方 aliases 中文匹配辅助：按 trials_company.aliases 回写 trials_company_event."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from database.models import TrialCompanyEvent


def build_alias_index_for_cn_match(
    alias_rows: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """由 alias 展开列表构建去重索引（同键保留首条），供线程只读查找.

    Args:
        alias_rows: ``fetch_all_for_alias_cn_match`` 返回的列表

    Returns:
        alias -> 标准企业字段字典
    """
    alias_index: dict[str, dict[str, Any]] = {}
    for item in alias_rows:
        alias = str(item.get("alias") or "").strip()
        if not alias or alias in alias_index:
            continue
        alias_index[alias] = dict(item)
    return alias_index


def apply_company_alias_match_to_entity(
    row: TrialCompanyEvent,
    standard_row: Mapping[str, Any],
) -> bool:
    """将命中的标准企业字段回写到 trials_company_event 实体（不 commit）.

    仅当 ``standard_row["is_manual"] == 1`` 时才会把 ``trials_company_event.is_manual`` 置 1。

    Args:
        row: 待更新的 ORM 实体
        standard_row: alias 索引中的标准企业记录

    Returns:
        成功应用返回 True；标准 clean_name 为空时返回 False
    """
    clean_name = str(standard_row.get("clean_name") or "").strip()
    if not clean_name:
        return False

    setattr(row, "clean_name", clean_name)
    category = standard_row.get("category")
    if category is not None:
        setattr(row, "category", category)
    for field in ("country", "province", "city", "district", "address"):
        value = standard_row.get(field)
        if value is not None:
            setattr(row, field, value)
    # 仅当标准企业 trials_company.is_manual=1 时，才锁定 trials_company_event 为人工维护
    if int(standard_row.get("is_manual") or 0):
        setattr(row, "is_manual", 1)
    return True
