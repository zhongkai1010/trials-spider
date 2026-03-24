"""region_dmfw_mca 相关的归类与辅助函数.

用于将民政部地名服务库的层级数据转换为统一区域表的中间结构.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from apps.region.constants import (
    COUNTRY_NAME_CHINA,
    TARGET_LEVEL_CITY,
    TARGET_LEVEL_DISTRICT,
    TARGET_LEVEL_PROVINCE,
    TARGET_LEVEL_STREET,
)
from apps.region.utils.search_keywords import (
    build_district_keywords,
    build_prefecture_keywords,
    build_province_keywords,
    build_street_keywords,
)
from common.database import SQLiteClient


def build_dmfw_flat_rows(
    db: SQLiteClient,
    logger: logging.Logger,
) -> List[Dict[str, Any]]:
    """从 region_dmfw_mca 构建 province/city/district/street 等层级的统一表行.

    规则：
    - level=1: 省级，target_level="province"，target_name=province
    - level=2: 地级市，target_level="city"，target_name=city
    - level=3: 区/县，target_level="district"，target_name=district
    - level=4: 乡镇/街道，target_level="street"，target_name=street
    - country_name 固定为 "中国"

    注意：
    - 如果某条记录缺少对应层级名称（如 level=3 但 district 为空），则跳过该条。
    - search_keywords 仅保留本级 target_name 相关关键词，不写入上级行政区名称。
    """
    sql = """
    SELECT code, level, type, province, city, district, street
    FROM region_dmfw_mca
    """
    records = db.query(sql)
    logger.info("  region_dmfw_mca 总记录数: %d", len(records))

    rows: List[Dict[str, Any]] = []

    level_map = {
        "1": TARGET_LEVEL_PROVINCE,
        "2": TARGET_LEVEL_CITY,
        "3": TARGET_LEVEL_DISTRICT,
        "4": TARGET_LEVEL_STREET,
    }

    for r in records:
        level_raw = (r.get("level") or "").strip()
        target_level = level_map.get(level_raw)
        if not target_level:
            continue

        admin_type = (r.get("type") or "").strip()
        province = (r.get("province") or "").strip()
        city = (r.get("city") or "").strip()
        district = (r.get("district") or "").strip()
        street = (r.get("street") or "").strip()

        # “市辖区”场景：源数据常出现 city 为空，此时回填为 province，避免城市层级缺失
        if admin_type == "市辖区" and province and not city:
            city = province

        if target_level == TARGET_LEVEL_PROVINCE:
            target_name = province
        elif target_level == TARGET_LEVEL_CITY:
            target_name = city
        elif target_level == TARGET_LEVEL_DISTRICT:
            target_name = district
        else:
            target_name = street

        if not target_name:
            continue

        if city == "":
            city = province

        code = (r.get("code") or "").strip()

        # 构造 full_path
        parts = [COUNTRY_NAME_CHINA]
        if province:
            parts.append(province)
        if city:
            parts.append(city)
        if district:
            parts.append(district)
        if street:
            parts.append(street)
        full_path = "/".join(parts)

        # 按层级构建 search_keywords
        if target_level == TARGET_LEVEL_PROVINCE:
            _, keywords = build_province_keywords(province)
        elif target_level == TARGET_LEVEL_CITY:
            _, keywords = build_prefecture_keywords(city)
        elif target_level == TARGET_LEVEL_DISTRICT:
            _, keywords = build_district_keywords(district, city_name=city)
        else:
            _, keywords = build_street_keywords(street)

        rows.append(
            {
                "target_level": target_level,
                "target_name": target_name,
                "ad_code": code,
                "country_name": COUNTRY_NAME_CHINA,
                "province_name": province,
                "city_name": city,
                "district_name": district,
                "street_name": street,
                "full_path": full_path,
                "search_keywords": keywords,
                "iso2_code": "",
                "iso3_code": "",
                "postal_code": "",
                "source_type": "dmfw_mca",
                "admin_type": admin_type,
            }
        )

    return rows
