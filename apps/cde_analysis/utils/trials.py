"""cde_trials 表数据处理工具模块"""

import orjson


def format_trial_data(trial_row: dict) -> dict:
    """格式化 cde_trials 表查询出来的数据

    对 applicant_name、principal_investigator_info 和 participating_institutions_info
    字段进行解析和格式化处理

    Args:
        trial_row: cde_trials 表查询出来的行数据（字典）

    Returns:
        dict: 格式化后的数据字典，包含以下字段：
            - applicant_names: 解析后的申办方信息列表（包含联系信息）
            - principal_investigators: 解析后的主要研究者信息列表
            - participating_institutions: 解析后的参与机构信息列表
            - original_data: 原始数据（包含所有字段）
    """
    formatted_data = {
        "original_data": trial_row,
        "applicant_names": [],
        "principal_investigators": [],
        "participating_institutions": [],
    }

    # 获取联系信息（所有申办方共享）
    contact_name = trial_row.get("contact_name", "")
    contact_landline = trial_row.get("contact_landline", "")
    contact_mobile = trial_row.get("contact_mobile", "")
    contact_email = trial_row.get("contact_email", "")
    contact_address = trial_row.get("contact_address", "")
    contact_zip_code = trial_row.get("contact_zip_code", "")

    # 解析 applicant_name（JSON 字符串数组），组装包含联系信息的申办方数据
    applicant_name_str = trial_row.get("applicant_name", "[]")
    try:
        applicant_names = orjson.loads(applicant_name_str)
        if isinstance(applicant_names, list):
            formatted_data["applicant_names"] = [
                {
                    "name": name,
                    "contact_name": contact_name,
                    "contact_landline": contact_landline,
                    "contact_mobile": contact_mobile,
                    "contact_email": contact_email,
                    "contact_address": contact_address,
                    "contact_zip_code": contact_zip_code,
                }
                for name in applicant_names
                if isinstance(name, str) and name
            ]
        else:
            formatted_data["applicant_names"] = []
    except Exception:
        formatted_data["applicant_names"] = []

    # 解析 principal_investigator_info（JSON 字符串数组）
    principal_investigator_info_str = trial_row.get("principal_investigator_info", "[]")
    try:
        investigators = orjson.loads(principal_investigator_info_str)
        if isinstance(investigators, list):
            formatted_data["principal_investigators"] = [
                {
                    "number": inv.get("number", ""),
                    "name": inv.get("name", ""),
                    "title": inv.get("title", ""),
                    "degree": inv.get("degree", ""),
                    "phone": inv.get("phone", ""),
                    "email": inv.get("email", ""),
                    "postal_address": inv.get("postal_address", ""),
                    "postal_code": inv.get("postal_code", ""),
                    "organization_name": inv.get("organization_name", ""),
                }
                for inv in investigators
                if isinstance(inv, dict)
            ]
        else:
            formatted_data["principal_investigators"] = []
    except Exception:
        formatted_data["principal_investigators"] = []

    # 解析 participating_institutions_info（JSON 字符串数组）
    participating_institutions_info_str = trial_row.get(
        "participating_institutions_info", "[]"
    )
    try:
        participating_institutions = orjson.loads(participating_institutions_info_str)
        if isinstance(participating_institutions, list):
            formatted_institutions = []
            for inst in participating_institutions:
                if not isinstance(inst, dict):
                    continue

                # 获取基础字段
                number = inst.get("number", "")
                organization_name = inst.get("organization_name", "")
                principal = inst.get("principal", "")
                region = inst.get("region", "")
                province = inst.get("province", "")
                city = inst.get("city", "")

                # 判断 principal 中是否包含 "、"
                if principal and "、" in principal:
                    # 拆分 principal
                    principals = [p.strip() for p in principal.split("、") if p.strip()]
                    # 为每个 principal 创建一行
                    for p in principals:
                        formatted_institutions.append(
                            {
                                "number": number,
                                "organization_name": organization_name,
                                "principal": p,
                                "region": region,
                                "province": province,
                                "city": city,
                            }
                        )
                else:
                    # 没有 "、" 或 principal 为空，直接添加
                    formatted_institutions.append(
                        {
                            "number": number,
                            "organization_name": organization_name,
                            "principal": principal,
                            "region": region,
                            "province": province,
                            "city": city,
                        }
                    )

            formatted_data["participating_institutions"] = formatted_institutions
        else:
            formatted_data["participating_institutions"] = []
    except Exception:
        formatted_data["participating_institutions"] = []

    return formatted_data
