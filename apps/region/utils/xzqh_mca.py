"""region_xzqh_mca 相关的归类与辅助函数.

用于从民政部行政区划数据构建统一区域表的中间结构.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from apps.region.constants import (
    COUNTRY_NAME_CHINA,
    TARGET_LEVEL_CITY,
    TARGET_LEVEL_DISTRICT,
    TARGET_LEVEL_PROVINCE,
)
from apps.region.utils.search_keywords import (
    build_district_keywords,
    build_prefecture_keywords,
    build_province_keywords,
)
from common.database import SQLiteClient
from database.region_xzqh_mca import (
    get_distinct_counties_by_province_prefecture,
    get_distinct_prefectures_by_province,
    get_distinct_provinces,
)


def _filter_keywords_by_target_name(target_name: str, keywords: List[str]) -> List[str]:
    """仅保留与 target_name 直接相关的关键词并去重（同名/包含关系）。"""
    t = (target_name or "").strip()
    if not t:
        return []
    filtered: List[str] = []
    for kw in keywords:
        s = (kw or "").strip()
        if not s:
            continue
        if s != t and s not in t and t not in s:
            continue
        if s not in filtered:
            filtered.append(s)
    if t not in filtered:
        filtered.insert(0, t)
    return filtered


def build_xzqh_province_city_rows(
    db: SQLiteClient,
    logger: logging.Logger,
) -> List[Dict[str, Any]]:
    """从 region_xzqh_mca 构建省/市/区县层级的统一表行.

    返回的每个 dict 仅包含统一表的一部分字段:
    - target_level（province / city / district）
    - target_name
    - country_name / province_name / city_name / district_name
    - full_path
    - search_keywords (List[str])
    - source_type = "xzqh_mca"
    """
    rows: List[Dict[str, Any]] = []

    # 省级
    province_records = get_distinct_provinces(db)
    logger.info("  region_xzqh_mca 省级数量: %d", len(province_records))

    for prov_row in province_records:
        province_raw = (prov_row.get("province") or "").strip()
        if not province_raw:
            continue

        province_name, kw_province = build_province_keywords(province_raw)
        if not province_name:
            province_name = province_raw
            kw_province = [province_name]
        kw_province = _filter_keywords_by_target_name(province_name, kw_province)

        rows.append(
            {
                "target_level": TARGET_LEVEL_PROVINCE,
                "target_name": province_name,
                "ad_code": "",  # TODO: 可按 admin_division_code 进一步完善
                "country_name": COUNTRY_NAME_CHINA,
                "province_name": province_name,
                "city_name": "",
                "district_name": "",
                "street_name": "",
                "full_path": f"{COUNTRY_NAME_CHINA}/{province_name}",
                "search_keywords": kw_province,
                "iso2_code": "",
                "iso3_code": "",
                "postal_code": "",
                "source_type": "xzqh_mca",
                "admin_type": "",
            }
        )

        # 地市级（prefecture）
        city_records = get_distinct_prefectures_by_province(db, province_raw)
        for city_row in city_records:
            prefecture_raw = (city_row.get("prefecture") or "").strip()
            if not prefecture_raw:
                continue

            city_name, kw_city = build_prefecture_keywords(prefecture_raw)
            if not city_name:
                city_name = prefecture_raw
                kw_city = [city_name] if city_name else []

            # 地市级 search_keywords 仅含本市相关词，不并入省级
            merged_kw_city: List[str] = []
            for kw in kw_city:
                if isinstance(kw, str) and kw and kw not in merged_kw_city:
                    merged_kw_city.append(kw)
            merged_kw_city = _filter_keywords_by_target_name(city_name, merged_kw_city)

            rows.append(
                {
                    "target_level": TARGET_LEVEL_CITY,
                    "target_name": city_name,
                    "ad_code": "",  # TODO: 可结合 admin_division_code 精细化
                    "country_name": COUNTRY_NAME_CHINA,
                    "province_name": province_name,
                    "city_name": city_name,
                    "district_name": "",
                    "street_name": "",
                    "full_path": f"{COUNTRY_NAME_CHINA}/{province_name}/{city_name}",
                    "search_keywords": merged_kw_city,
                    "iso2_code": "",
                    "iso3_code": "",
                    "postal_code": "",
                    "source_type": "xzqh_mca",
                    "admin_type": "",
                }
            )

            # 区/县级（county）
            county_records = get_distinct_counties_by_province_prefecture(db, province_raw, prefecture_raw)
            for county_row in county_records:
                district_raw = (county_row.get("county") or "").strip()
                if not district_raw:
                    continue

                district_name, kw_district = build_district_keywords(
                    district_raw,
                    city_name=city_name,
                )
                if not district_name:
                    district_name = district_raw
                    kw_district = [district_name] if district_name else []

                # 区/县级 search_keywords 仅含本区县相关词，不并入市、省
                merged_kw_district: List[str] = []
                for kw in kw_district:
                    if isinstance(kw, str) and kw and kw not in merged_kw_district:
                        merged_kw_district.append(kw)
                merged_kw_district = _filter_keywords_by_target_name(district_name, merged_kw_district)

                rows.append(
                    {
                        "target_level": TARGET_LEVEL_DISTRICT,
                        "target_name": district_name,
                        "ad_code": "",
                        "country_name": COUNTRY_NAME_CHINA,
                        "province_name": province_name,
                        "city_name": city_name,
                        "district_name": district_name,
                        "street_name": "",
                        "full_path": f"{COUNTRY_NAME_CHINA}/{province_name}/{city_name}/{district_name}",
                        "search_keywords": merged_kw_district,
                        "iso2_code": "",
                        "iso3_code": "",
                        "postal_code": "",
                        "source_type": "xzqh_mca",
                        "admin_type": "",
                    }
                )

    return rows
