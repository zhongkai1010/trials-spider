"""region_country_code 相关的归类与辅助函数。

将国家/地区代码表转换为 region_unified_flat 需要的中间行结构。
"""

from __future__ import annotations

from typing import Any, Dict, List

from apps.region.constants import COUNTRY_NAME_CHINA, TARGET_LEVEL_COUNTRY


def build_country_unified_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """根据 region_country_code 基础字段构建统一区域表的国家层级行。

    输入 rows 一般来自 database.region_country_code.get_region_country_code_basic_rows。

    返回的每个 dict 包含：
    - target_level: 固定为 "country"
    - target_name: name_zh
    - ad_code: numeric_code
    - country_name: name_zh（若为空则使用 COUNTRY_NAME_CHINA）
    - full_path: 使用 target_name
    - search_keywords: [name_zh, name_en, iso2, iso3, numeric_code, phone_code, domain_suffix] 中非空值
    - iso2_code / iso3_code / postal_code / source_type / admin_type
    """
    unified_rows: List[Dict[str, Any]] = []
    for r in rows:
        target_name = (r.get("name_zh") or "").strip()
        if not target_name:
            continue

        keywords: List[str] = [target_name]
        for key in ("name_en", "iso2", "iso3", "numeric_code", "phone_code", "domain_suffix"):
            val = r.get(key)
            if val:
                sval = str(val).strip()
                if sval and sval not in keywords:
                    keywords.append(sval)

        unified_rows.append(
            {
                "target_level": TARGET_LEVEL_COUNTRY,
                "target_name": target_name,
                "ad_code": (r.get("numeric_code") or "").strip(),
                "country_name": target_name or COUNTRY_NAME_CHINA,
                "province_name": "",
                "city_name": "",
                "district_name": "",
                "street_name": "",
                "full_path": target_name,
                "search_keywords": keywords,
                "iso2_code": (r.get("iso2") or "").strip(),
                "iso3_code": (r.get("iso3") or "").strip(),
                "postal_code": "",
                "source_type": "country_code",
                "admin_type": "",
            }
        )

    return unified_rows

