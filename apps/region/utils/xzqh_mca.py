"""region_xzqh_mca 相关的归类与辅助函数.

用于从民政部行政区划数据构建统一区域表的中间结构.
"""

from __future__ import annotations

from typing import Any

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
from common.log import Logger


def _filter_keywords_by_target_name(target_name: str, keywords: list[str]) -> list[str]:
    """仅保留与 target_name 直接相关的关键词并去重（同名/包含关系）。"""
    t = (target_name or "").strip()
    if not t:
        return []
    filtered: list[str] = []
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
    province_records: list[str],
    prefectures_by_province: dict[str, list[str]],
    counties_by_province_prefecture: dict[tuple[str, str], list[str]],
    logger: Logger,
) -> list[dict[str, Any]]:
    """从预查询的分组数据构建省/市/区县层级的统一表行（纯转换，不访问数据库）。

    Args:
        province_records: 省份名称列表（已去重）。
        prefectures_by_province: 省份名称 → 地市名称列表的映射。
        counties_by_province_prefecture: (省份, 地市) → 区县名称列表的映射。
        logger: 日志记录器。

    Returns:
        统一表行列表，包含 target_level / target_name / 层级路径 / search_keywords 等字段。
    """
    rows: list[dict[str, Any]] = []

    for province_raw in province_records:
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
        prefecture_names = prefectures_by_province.get(province_raw, [])
        for prefecture_raw in prefecture_names:
            prefecture_raw = prefecture_raw.strip()
            if not prefecture_raw:
                continue

            city_name, kw_city = build_prefecture_keywords(prefecture_raw)
            if not city_name:
                city_name = prefecture_raw
                kw_city = [city_name] if city_name else []

            # 地市级 search_keywords 仅含本市相关词，不并入省级
            merged_kw_city: list[str] = []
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
            county_records = counties_by_province_prefecture.get((province_raw, prefecture_raw), [])
            for district_raw in county_records:
                district_raw = district_raw.strip()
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
                merged_kw_district: list[str] = []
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
