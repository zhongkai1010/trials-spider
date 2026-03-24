from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

from common.address_types import RegionIndexes, RegionJson


def _find_best_matches(text: str, mapping: Dict[str, str]) -> List[str]:
    """在文本中查找映射表中最长匹配名称，返回所有并列 code（去重后）。"""
    # 1) 扫描所有候选别名，保留“最长命中”集合（并列保留）
    best_codes: List[str] = []
    best_len = 0
    seen: Set[str] = set()
    for name, code in mapping.items():
        if not name or not code:
            continue
        if name not in text:
            continue
        name_len = len(name)
        if name_len > best_len:
            best_len = name_len
            best_codes = [code]
            seen = {code}
            continue
        if name_len == best_len and code not in seen:
            best_codes.append(code)
            seen.add(code)
    return best_codes

def _pick_one(codes: List[str]) -> Optional[str]:
    """稳定选取一个 code：按字典序最小值。"""
    # 2) 当收敛后仍有多候选时，做稳定选择（可复现）
    if not codes:
        return None
    return sorted(codes)[0]


def _decode_names_by_level(
    code: Optional[str],
    *,
    level: str,
    idx: RegionIndexes,
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """按层级解码 full_path，返回 (province, city, district)。"""
    # 3) 将 code 反查为 full_path，再按 level 解码省/市/区
    if not code:
        return None, None, None
    path = idx.full_path_by_code.get(code, "")
    parts = [p for p in path.split("/") if p]
    if not parts:
        return None, None, None

    if level == "district":
        if len(parts) >= 4:
            return parts[-3], parts[-2], parts[-1]
        if len(parts) == 3:
            if parts[0] == "中国":
                return parts[1], parts[1], parts[2]
            return parts[0], parts[1], parts[2]
        if len(parts) == 2:
            return parts[-1], None, None
        return parts[-1], None, None

    if level == "city":
        if len(parts) >= 3:
            return parts[-2], parts[-1], None
        if len(parts) == 2:
            return parts[-1], parts[-1], None
        return parts[-1], None, None

    if len(parts) >= 2:
        return parts[-1], None, None
    return None, None, None


def parse_address_with_region_json(
    address: str, data: RegionJson
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """使用 address.json 的索引解析地址文本，返回 (省名, 市名, 区名)。"""
    # 0) 输入校验：空地址直接返回空三元组
    if not address or not address.strip():
        return None, None, None

    text = address.strip()
    idx = data.indexes

    # 1) 取并列最长候选（区县优先，其次城市，最后省份）
    district_codes = _find_best_matches(text, idx.district_names)
    city_codes = _find_best_matches(text, idx.city_names)
    province_codes = _find_best_matches(text, idx.province_names)

    # 2) district 分支：先校验单候选，再用 city/province 逐步收敛
    if district_codes:
        if len(district_codes) == 1:
            single_district = district_codes[0]
            single_city = idx.parent_code.get(single_district)
            single_province = idx.parent_code.get(single_city or "")

            # 2.1) 单 district 也必须与文本中的 city/province 候选一致
            if city_codes and single_city not in city_codes:
                district_codes = []
            elif province_codes and single_province not in province_codes:
                district_codes = []
            else:
                return _decode_names_by_level(single_district, level="district", idx=idx)

        if not district_codes:
            # 2.2) 单 district 与上级冲突：降级到 city/province 分支
            pass

        # 2.3) 用 city 候选做交集收敛（保留父 city 命中的 district）
        district_city_codes = {idx.parent_code.get(c) for c in district_codes}
        district_city_codes.discard(None)
        if city_codes:
            city_intersection = district_city_codes.intersection(city_codes)
            if city_intersection:
                district_codes = [c for c in district_codes if idx.parent_code.get(c) in city_intersection]
            else:
                # 文本已明确给出 city，但与 district 父城市完全冲突 -> 丢弃 district，降级到 city/province
                district_codes = []

        if len(district_codes) == 1:
            return _decode_names_by_level(district_codes[0], level="district", idx=idx)

        # 2.4) 若仍多候选，再用 province 候选做二次收敛
        if province_codes:
            district_codes = [
                c for c in district_codes if idx.parent_code.get(idx.parent_code.get(c, ""), "") in province_codes
            ]

        # 2.5) 仍冲突则稳定选一条
        picked_district = _pick_one(district_codes)
        if picked_district:
            return _decode_names_by_level(picked_district, level="district", idx=idx)

    # 3) city 分支：无 district 可用时，用 province 做收敛
    if city_codes:
        if len(city_codes) == 1:
            return _decode_names_by_level(city_codes[0], level="city", idx=idx)

        # 3.1) 多 city 候选时，先按 province 候选过滤
        if province_codes:
            city_codes = [c for c in city_codes if idx.parent_code.get(c) in province_codes]

        # 3.2) 仍多候选时稳定选一条
        picked_city = _pick_one(city_codes)
        if picked_city:
            return _decode_names_by_level(picked_city, level="city", idx=idx)

    # 4) 最后兜底：仅返回省级
    picked_province = _pick_one(province_codes)
    if picked_province:
        return _decode_names_by_level(picked_province, level="province", idx=idx)

    return None, None, None
