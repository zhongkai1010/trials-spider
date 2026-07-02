"""从 cde_trial 单条记录解析出 cde_trial_institution、cde_trial_investigator、
cde_trial_sponsor 的待 upsert 数据。
"""

from typing import Any

import orjson

from common.company_split import split_company_names
from common.str_utils import prefer, val


def extract_institutions(row: dict[str, Any]) -> list[dict[str, Any]]:
    """从 cde_trial 单条记录解析出 cde_trial_institution 待 upsert 列表。

    从 principal_investigator_info（组长单位，is_lead_unit=1）、participating_institutions_info
    （参与机构，is_lead_unit=0）提取并去重，同一机构只保留一条，组长优先；参与机构可补充
    country_or_region、province、city。每条含 registration_number、institution_name、is_lead_unit、
    country_or_region、province、city、postal_address 及试验维度字段，可直接传给 upsert_record。
    """
    reg = val(row.get("registration_number"))
    if not reg:
        return []

    trial_dimensions = {
        "first_public_info_date": row.get("first_public_info_date"),
        "trial_classification": val(row.get("trial_classification")) or None,
        "trial_phase": val(row.get("trial_phase")) or None,
        "trial_phase_clean": val(row.get("trial_phase")) or None,
        "design_type": val(row.get("design_type")) or None,
        "trial_scope": val(row.get("trial_scope")) or None,
        "trial_status": val(row.get("trial_status")) or None,
    }

    collected: dict[str, dict[str, Any]] = {}

    # 先处理组长单位：is_lead_unit=1，postal_address 来自 principal
    raw_principal = row.get("principal_investigator_info")
    try:
        principal_list = orjson.loads(raw_principal) if raw_principal else []
    except (orjson.JSONDecodeError, TypeError):
        principal_list = []
    if not isinstance(principal_list, list):
        principal_list = []

    for item in principal_list:
        if not isinstance(item, dict):
            continue
        org = val(item.get("organization_name"))
        if not org:
            continue
        if org in collected:
            r = collected[org]
            r["postal_address"] = prefer(val(item.get("postal_address")), r.get("postal_address"))
            continue
        collected[org] = {
            "institution_name": org,
            "is_lead_unit": 1,
            "country_or_region": None,
            "province": None,
            "city": None,
            "postal_address": val(item.get("postal_address")),
        }

    # 再处理参与机构：is_lead_unit=0，可补充已存在机构的 country_or_region/province/city
    raw_participating = row.get("participating_institutions_info")
    try:
        participating_list = orjson.loads(raw_participating) if raw_participating else []
    except (orjson.JSONDecodeError, TypeError):
        participating_list = []
    if not isinstance(participating_list, list):
        participating_list = []

    for item in participating_list:
        if not isinstance(item, dict):
            continue
        org = val(item.get("organization_name"))
        if not org:
            continue
        if org in collected:
            r = collected[org]
            r["country_or_region"] = prefer(val(item.get("region")), r.get("country_or_region"))
            r["province"] = prefer(val(item.get("province")), r.get("province"))
            r["city"] = prefer(val(item.get("city")), r.get("city"))
            continue
        collected[org] = {
            "institution_name": org,
            "is_lead_unit": 0,
            "country_or_region": val(item.get("region")),
            "province": val(item.get("province")),
            "city": val(item.get("city")),
            "postal_address": None,
        }

    # 为每条附加 registration_number 与试验维度字段，便于 upsert_record(**d)
    out: list[dict[str, Any]] = []
    for v in collected.values():
        d = dict(v)
        d["registration_number"] = reg
        d.update(trial_dimensions)
        out.append(d)
    return out


def extract_investigators(row: dict[str, Any]) -> list[dict[str, Any]]:
    """从 cde_trial 单条记录解析出 cde_trial_investigator 待 upsert 列表。

    合并 principal_investigator_info（主要研究者，is_principal_investigator=1）与
    participating_institutions_info（参与机构研究者，is_principal_investigator=0；principal 按「、」拆分）。
    每条含 registration_number、institution_name、name、degree、professional_title、phone、email、
    postal_address、postal_code、country_or_region、province、city、is_principal_investigator，
    可直接传给 upsert_cde_trial_investigator(db, **d)。
    """
    reg = val(row.get("registration_number"))
    if not reg:
        return []

    trial_dimensions = {
        "first_public_info_date": row.get("first_public_info_date"),
        "trial_classification": val(row.get("trial_classification")) or None,
        "trial_phase": val(row.get("trial_phase")) or None,
        "trial_phase_clean": val(row.get("trial_phase")) or None,
        "design_type": val(row.get("design_type")) or None,
        "trial_scope": val(row.get("trial_scope")) or None,
        "trial_status": val(row.get("trial_status")) or None,
    }

    out: list[dict[str, Any]] = []

    # 主要研究者：principal_investigator_info
    raw = row.get("principal_investigator_info")
    try:
        principal_list = orjson.loads(raw) if raw else []
    except (orjson.JSONDecodeError, TypeError):
        principal_list = []
    if isinstance(principal_list, list):
        for inv in principal_list:
            if not isinstance(inv, dict):
                continue
            org = val(inv.get("organization_name"))
            nm = val(inv.get("name"))
            if not org or not nm:
                continue
            out.append(
                {
                    "registration_number": reg,
                    "institution_name": org,
                    "name": nm,
                    "degree": val(inv.get("degree")) or None,
                    "professional_title": val(inv.get("title")) or None,
                    "phone": val(inv.get("phone")) or None,
                    "email": val(inv.get("email")) or None,
                    "postal_address": val(inv.get("postal_address")) or None,
                    "postal_code": val(inv.get("postal_code")) or None,
                    "country_or_region": None,
                    "province": None,
                    "city": None,
                    "is_principal_investigator": 1,
                }
            )

    # 参与机构研究者：participating_institutions_info，principal 含「、」时拆成多条
    raw = row.get("participating_institutions_info")
    try:
        participating_list = orjson.loads(raw) if raw else []
    except (orjson.JSONDecodeError, TypeError):
        participating_list = []
    if isinstance(participating_list, list):
        for inst in participating_list:
            if not isinstance(inst, dict):
                continue
            org = val(inst.get("organization_name"))
            principal = (inst.get("principal") or "").strip()
            region = inst.get("region") or ""
            province = inst.get("province") or ""
            city = inst.get("city") or ""
            if not org:
                continue
            if principal and "、" in principal:
                for p in [x.strip() for x in principal.split("、") if x.strip()]:
                    out.append(
                        {
                            "registration_number": reg,
                            "institution_name": org,
                            "name": p,
                            "degree": None,
                            "professional_title": None,
                            "phone": None,
                            "email": None,
                            "postal_address": None,
                            "postal_code": None,
                            "country_or_region": val(region) or None,
                            "province": val(province) or None,
                            "city": val(city) or None,
                            "is_principal_investigator": 0,
                        }
                    )
            else:
                if not principal:
                    continue
                out.append(
                    {
                        "registration_number": reg,
                        "institution_name": org,
                        "name": principal,
                        "degree": None,
                        "professional_title": None,
                        "phone": None,
                        "email": None,
                        "postal_address": None,
                        "postal_code": None,
                        "country_or_region": val(region) or None,
                        "province": val(province) or None,
                        "city": val(city) or None,
                        "is_principal_investigator": 0,
                    }
                )

    # 同一试验内 (机构, 姓名) 去重；主要研究者标记优先保留
    deduped: dict[tuple[str, str, str], dict[str, Any]] = {}
    for item in out:
        key = (item["registration_number"], item["institution_name"], item["name"])
        prev = deduped.get(key)
        if prev is None or int(item.get("is_principal_investigator") or 0) == 1:
            deduped[key] = item
    for item in deduped.values():
        item.update(trial_dimensions)
    return list(deduped.values())


def parse_applicant_institution_names(raw: Any) -> list[str]:
    """从 ``applicant_name`` JSON 字符串解析申办方名称列表.

    字段通常为 JSON 字符串数组（如 ``["企业A","企业B"]``）；每项仍会经
    ``split_company_names`` 拆分并去重。解析失败时回退为普通文本拆分。

    Args:
        raw: ``cde_trial.applicant_name`` 原始值。

    Returns:
        去重后的企业名称列表；无有效名称时返回空列表。
    """
    seen: set[str] = set()
    result: list[str] = []

    def _collect(text: str) -> None:
        for name in split_company_names(text):
            if name in seen:
                continue
            seen.add(name)
            result.append(name)

    if raw is None:
        return []
    text = str(raw).strip()
    if not text:
        return []

    try:
        parsed = orjson.loads(text)
    except (orjson.JSONDecodeError, TypeError):
        _collect(text)
        return result

    if isinstance(parsed, list):
        for item in parsed:
            if isinstance(item, str):
                _collect(item)
            elif isinstance(item, dict):
                for key in ("institution_name", "name", "company_name"):
                    value = item.get(key)
                    if value:
                        _collect(str(value))
                        break
        if result:
            return result

    if isinstance(parsed, str):
        _collect(parsed)
        return result

    _collect(text)
    return result


def extract_sponsors(row: dict[str, Any]) -> list[dict[str, Any]]:
    """从 cde_trial 单条记录解析出 cde_trial_sponsor 待 upsert 列表。

    从 applicant_name（JSON 字符串数组）与 contact_* 得到申办方及联系信息。每条含
    registration_number、name、contact_name、contact_landline、contact_mobile、
    contact_email、contact_postal_address、contact_postal_code，
    可直接传给 upsert_cde_trial_sponsor(db, **d)。
    """
    reg = val(row.get("registration_number"))
    if not reg:
        return []

    contact_name = row.get("contact_name") or ""
    contact_landline = row.get("contact_landline") or ""
    contact_mobile = row.get("contact_mobile") or ""
    contact_email = row.get("contact_email") or ""
    contact_address = row.get("contact_address") or ""
    contact_zip_code = row.get("contact_zip_code") or ""

    trial_dimensions = {
        "first_public_info_date": row.get("first_public_info_date"),
        "trial_classification": val(row.get("trial_classification")) or None,
        "trial_phase": val(row.get("trial_phase")) or None,
        "trial_phase_clean": val(row.get("trial_phase")) or None,
        "design_type": val(row.get("design_type")) or None,
        "trial_scope": val(row.get("trial_scope")) or None,
        "trial_status": val(row.get("trial_status")) or None,
    }

    out: list[dict[str, Any]] = []
    try:
        raw = orjson.loads(row.get("applicant_name") or "[]")
        if not isinstance(raw, list):
            return []
        for name in raw:
            if not isinstance(name, str) or not name.strip():
                continue
            out.append(
                {
                    "registration_number": reg,
                    "name": name.strip(),
                    "contact_name": val(contact_name) or None,
                    "contact_landline": val(contact_landline) or None,
                    "contact_mobile": val(contact_mobile) or None,
                    "contact_email": val(contact_email) or None,
                    "contact_postal_address": val(contact_address) or None,
                    "contact_postal_code": val(contact_zip_code) or None,
                    **trial_dimensions,
                }
            )
    except (orjson.JSONDecodeError, TypeError):
        pass
    return out
