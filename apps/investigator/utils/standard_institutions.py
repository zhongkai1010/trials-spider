"""标准机构行查询与同步 payload 辅助（研究者 standard worker 使用）."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional


def find_sync_payload_for_institution_name(
    inst_rows: List[Dict[str, Any]],
    institution_name: str,
) -> Optional[Dict[str, Optional[str]]]:
    """在标准机构行中查找与 institution_name 完全相等的 name。

    Args:
        inst_rows: 标准机构全表查询结果。
        institution_name: 待匹配的机构名称。

    Returns:
        含 institution_clean_name、country、province、city、district、address；未匹配返回 None。
    """
    needle = (institution_name or "").strip()
    if not needle:
        return None
    # region 遍历标准机构行，按 name 精确匹配
    for r in inst_rows or []:
        name = str(r.get("name") or "").strip()
        if needle == name:
            clean_name = str(r.get("clean_name") or "").strip()
            return {
                "institution_clean_name": clean_name or name or None,
                "country": str(r.get("country") or "").strip() or None,
                "province": str(r.get("province") or "").strip() or None,
                "city": str(r.get("city") or "").strip() or None,
                "district": str(r.get("district") or "").strip() or None,
                "address": str(r.get("address") or "").strip() or None,
            }
    # endregion
    return None
