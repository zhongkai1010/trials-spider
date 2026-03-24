from __future__ import annotations

from typing import Optional

from common.address import find_best_match
from common.address_types import RegionJson


def parse_district_with_region_json(
    province_text: str,
    city_text: str,
    district_text: str,
    data: RegionJson,
) -> Optional[str]:
    """仅从省/市/区三个字段匹配出区名（不解析 province/city）。"""
    if not province_text or not province_text.strip():
        return None
    if not city_text or not city_text.strip():
        return None
    if not district_text or not district_text.strip():
        return None

    idx = data.indexes

    province_code = find_best_match(province_text.strip(), idx.province_names)
    if not province_code:
        return None

    city_code: Optional[str] = None
    best_city_len = 0
    for name, code in idx.city_names.items():
        if not name:
            continue
        if name not in city_text:
            continue
        if idx.parent_code.get(code) != province_code:
            continue
        if len(name) > best_city_len:
            best_city_len = len(name)
            city_code = code

    if not city_code:
        return None

    district_code: Optional[str] = None
    best_district_len = 0
    for name, code in idx.district_names.items():
        if not name:
            continue
        if name not in district_text:
            continue
        if idx.parent_code.get(code) != city_code:
            continue
        if len(name) > best_district_len:
            best_district_len = len(name)
            district_code = code

    if not district_code:
        return None

    path = idx.full_path_by_code.get(district_code, "")
    parts = [p for p in path.split("/") if p]
    if len(parts) >= 4:
        return parts[-1]
    if len(parts) == 3:
        return parts[-1]
    if len(parts) == 2:
        return parts[-1]
    return None

