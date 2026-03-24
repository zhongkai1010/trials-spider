from __future__ import annotations

from typing import Optional

from common.address import find_best_match
from common.address_types import RegionJson


def parse_province_with_region_json(address: str, data: RegionJson) -> Optional[str]:
    """仅从 address 文本解析出省名（不解析市/区）。"""
    if not address or not address.strip():
        return None

    text = address.strip()
    idx = data.indexes

    province_code = find_best_match(text, idx.province_names)
    if not province_code:
        return None

    path = idx.full_path_by_code.get(province_code, "")
    parts = [p for p in path.split("/") if p]
    if len(parts) >= 2:
        # province code 的 full_path 形如 country/province，省级名称应取最后一段
        return parts[-1]
    if len(parts) == 1:
        return parts[-1]
    return None

