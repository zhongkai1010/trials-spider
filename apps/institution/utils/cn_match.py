"""中文匹配（cn_match）业务辅助：标准机构行写回与行政区划回退解析。

供 `workers/9_cn_match/task` 等调用；不包含线程/进度条逻辑。
"""

from typing import Dict, Literal, Mapping, Tuple

from common.address_types import RegionJson
from common.address_region import parse_address_with_region_json
from common.address_city import parse_city_with_region_json
from common.address_district import parse_district_with_region_json
from common.address_province import parse_province_with_region_json

from common.database import SQLiteClient
from database.trials_institution_names import (
    update_location_fields,
    update_name_location_and_manual,
)


def apply_standard_match(
    db_client: SQLiteClient,
    record_id: int,
    standard_row: Dict[str, object] | None,
) -> bool:
    """若标准行存在且至少有一个可写回字段，则更新库并返回 True。

    Args:
        db_client: 数据库客户端。
        record_id: trials_institution_names 主键。
        standard_row: 预加载索引中的标准行；为 None 时不更新。

    Returns:
        是否已执行更新。
    """
    if standard_row is None:
        return False
    standard_clean_name = str(standard_row.get("clean_name") or "").strip() or None
    country = str(standard_row.get("country") or "").strip() or None
    province = str(standard_row.get("province") or "").strip() or None
    city = str(standard_row.get("city") or "").strip() or None
    district = str(standard_row.get("district") or "").strip() or None
    address = str(standard_row.get("address") or "").strip() or None
    if not (standard_clean_name or country or province or city or district or address):
        return False
    update_name_location_and_manual(
        db_client,
        record_id,
        clean_name=standard_clean_name,
        country=country,
        province=province,
        city=city,
        district=district,
        address=address,
        is_manual=1,
    )
    return True


def _try_hierarchy_region(
    db_client: SQLiteClient,
    record_id: int,
    row: Mapping[str, object],
    standard_region_json: RegionJson,
) -> bool:
    """在 address 为空时按省→市→区分别解析并写回。

    Args:
        db_client: 数据库客户端。
        record_id: 记录主键。
        row: 当前候选行（含 province/city/district 原始字段）。
        standard_region_json: 行政区划 JSON。

    Returns:
        只要至少一个字段（省/市/区）匹配成功并写回，则返回 True。
    """
    province_raw = str(row.get("province") or "").strip()
    city_raw = str(row.get("city") or "").strip()
    district_raw = str(row.get("district") or "").strip()
    parsed_province = parse_province_with_region_json(province_raw, standard_region_json)
    parsed_city = parse_city_with_region_json(
        province_raw,
        city_raw,
        standard_region_json,
    )
    parsed_district = parse_district_with_region_json(
        province_raw,
        city_raw,
        district_raw,
        standard_region_json,
    )
    if not (parsed_province or parsed_city or parsed_district):
        return False
    update_location_fields(
        db_client,
        record_id=record_id,
        province=parsed_province,
        city=parsed_city,
        district=parsed_district,
        only_when_not_manual=True,
    )
    return True


def region_fallback_stats(
    db_client: SQLiteClient,
    record_id: int,
    row: Mapping[str, object],
    standard_region_json: RegionJson,
) -> Tuple[bool, Literal["updated", "skipped"]]:
    """未命中标准机构时，用 region JSON 从 address 或省市区字段解析并回写。

    Args:
        db_client: 数据库客户端。
        record_id: 记录主键。
        row: 当前候选行。
        standard_region_json: 行政区划 JSON。

    Returns:
        (是否计入 processed, 本分支结果 updated 或 skipped)。
        address 为空且走层级解析时，与历史逻辑一致不计入 processed。
    """
    record_address = str(row.get("address") or "").strip()
    if not record_address:
        ok = _try_hierarchy_region(db_client, record_id, row, standard_region_json)
        if ok:
            update_location_fields(
                db_client,
                record_id=record_id,
                country="中国",
                only_when_not_manual=True,
            )
        return (False, "updated" if ok else "skipped")
    parsed_province, parsed_city, parsed_district = parse_address_with_region_json(
        record_address,
        standard_region_json,
    )
    if not (parsed_province or parsed_city or parsed_district):
        return (True, "skipped")
    update_location_fields(
        db_client,
        record_id=record_id,
        country="中国",
        province=parsed_province,
        city=parsed_city,
        district=parsed_district,
        only_when_not_manual=True,
    )
    return (True, "updated")
