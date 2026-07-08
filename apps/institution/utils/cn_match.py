"""中文匹配（cn_match）业务辅助：标准机构行写回与行政区划回退解析。"""

from collections.abc import Mapping
from typing import Literal

from common.address_region import parse_address_with_region_json
from common.address_types import RegionJson
from database.repositories.institution.trials_institution_project import TrialsInstitutionProjectRepository


def apply_standard_match(
    repo: TrialsInstitutionProjectRepository,
    record_id: int,
    standard_row: dict[str, object] | None,
) -> bool:
    """若标准行存在且至少有一个可写回字段，则更新库并返回 True。"""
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
    # 仅当标准机构 trials_institution.is_manual=1 时，才锁定 trials_institution_project
    mark_manual = int(str(standard_row.get("is_manual") or "0") or 0) == 1
    repo.update_name_location_and_manual(
        record_id,
        clean_name=standard_clean_name,
        country=country,
        province=province,
        city=city,
        district=district,
        address=address,
        mark_manual=mark_manual,
    )
    return True


def region_fallback_stats(
    repo: TrialsInstitutionProjectRepository,
    record_id: int,
    row: Mapping[str, object],
    standard_region_json: RegionJson,
) -> tuple[bool, Literal["updated", "skipped"]]:
    """未命中标准机构时，用 region JSON 从 address 或省市区字段解析并回写。"""
    record_address = str(row.get("address") or "").strip()
    if not record_address:
        ok = _try_hierarchy_region(repo, record_id, row, standard_region_json)
        if ok:
            repo.update_location_fields(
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
    repo.update_location_fields(
        record_id=record_id,
        country="中国",
        province=parsed_province,
        city=parsed_city,
        district=parsed_district,
        only_when_not_manual=True,
    )
    return (True, "updated")


def build_region_fallback_update(
    row: Mapping[str, object],
    standard_region_json: RegionJson,
) -> dict[str, object] | None:
    """根据候选行构造地址回退批量更新 payload。

    与 ``region_fallback_stats`` 使用相同解析逻辑，但不直接写库，供 worker
    累积后批量提交。
    """
    record_id = int(str(row.get("id") or "0") or 0)
    if not record_id:
        return None

    record_address = str(row.get("address") or "").strip()
    if record_address:
        parsed_province, parsed_city, parsed_district = parse_address_with_region_json(
            record_address,
            standard_region_json,
        )
    else:
        province_raw = str(row.get("province") or "").strip()
        city_raw = str(row.get("city") or "").strip()
        district_raw = str(row.get("district") or "").strip()
        clean_name = str(row.get("clean_name") or "").strip()
        combined = f"{province_raw}{city_raw}{district_raw}{clean_name}"
        if not combined.strip():
            return None
        parsed_province, parsed_city, parsed_district = parse_address_with_region_json(
            combined,
            standard_region_json,
        )

    if not (parsed_province or parsed_city or parsed_district):
        return None
    return {
        "id": record_id,
        "country": "中国",
        "province": parsed_province,
        "city": parsed_city,
        "district": parsed_district,
    }


def _try_hierarchy_region(
    repo: TrialsInstitutionProjectRepository,
    record_id: int,
    row: Mapping[str, object],
    standard_region_json: RegionJson,
) -> bool:
    """在 address 为空时将 province/city/district/clean_name 拼接后整体解析并写回。"""
    province_raw = str(row.get("province") or "").strip()
    city_raw = str(row.get("city") or "").strip()
    district_raw = str(row.get("district") or "").strip()
    clean_name = str(row.get("clean_name") or "").strip()
    combined = f"{province_raw}{city_raw}{district_raw}{clean_name}"
    if not combined.strip():
        return False
    parsed_province, parsed_city, parsed_district = parse_address_with_region_json(
        combined,
        standard_region_json,
    )
    if not (parsed_province or parsed_city or parsed_district):
        return False
    repo.update_location_fields(
        record_id=record_id,
        province=parsed_province,
        city=parsed_city,
        district=parsed_district,
        only_when_not_manual=True,
    )
    return True
