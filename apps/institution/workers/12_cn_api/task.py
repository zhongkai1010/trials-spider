"""中文机构 API 任务处理模块。"""

from __future__ import annotations

from typing import Any

from common.database import SQLiteClient
from database.trials_institution_names import update_names_by_clean_name_to_standard
from utils.aliases import append_alias_to_standard


def task(
    db: SQLiteClient,
    *,
    item: dict[str, Any],
    standard_alias_index: dict[str, dict[str, Any]],
) -> dict[str, int]:
    """处理单条 clean_name + api_data 并回写数据库。"""
    stats = {
        "processed": 1,
        "matched": 0,
        "alias_updated": 0,
        "names_updated_rows": 0,
        "skipped": 0,
        "error": 0,
    }
    clean_name = str(item.get("clean_name") or "").strip()
    api_data = item.get("api_data")
    if not clean_name or not isinstance(api_data, dict):
        stats["skipped"] += 1
        return stats

    full_name = str(api_data.get("full_name") or "").strip()
    if not full_name:
        stats["error"] += 1
        return stats

    standard_row = standard_alias_index.get(full_name)
    if not standard_row:
        stats["skipped"] += 1
        return stats

    stats["matched"] += 1
    stats["alias_updated"] += append_alias_to_standard(
        db,
        standard_row=standard_row,
        alias_to_append=clean_name,
    )
    n = update_names_by_clean_name_to_standard(
        db,
        old_clean_name=clean_name,
        new_clean_name=str(standard_row.get("clean_name") or "").strip(),
        country=str(standard_row.get("country") or "").strip(),
        province=str(standard_row.get("province") or "").strip(),
        city=str(standard_row.get("city") or "").strip(),
        district=str(standard_row.get("district") or "").strip(),
        address=str(standard_row.get("address") or "").strip(),
        is_manual=1,
        auto_commit=True,
    )
    stats["names_updated_rows"] += int(n)
    return stats
