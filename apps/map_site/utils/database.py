"""
数据库操作模块（SOP 站点名称映射版）

提供站点名称映射相关的数据库操作功能。
"""

import json
from typing import Dict, List, Optional, Tuple

import cpca  # type: ignore[import-untyped]

from common.sqlite import SQLiteClient

from utils.utils import classify_name, normalize_name


def parse_address(address: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """解析地址，提取省市区信息

    Args:
        address: 地址字符串

    Returns:
        Tuple[Optional[str], Optional[str], Optional[str]]: (省, 市, 区)
    """
    if not address or not address.strip():
        return None, None, None

    try:
        # 使用 cpca 解析地址
        result = cpca.transform([address])
        if result is not None and len(result) > 0:
            province = result.iloc[0]["省"]
            city = result.iloc[0]["市"]
            district = result.iloc[0]["区"]

            # 处理空值（cpca 可能返回空字符串或 NaN）
            province = province if province and str(province).strip() != "" else None
            city = city if city and str(city).strip() != "" else None
            district = district if district and str(district).strip() != "" else None

            return province, city, district
    except Exception:
        # 如果解析失败，返回 None
        pass

    return None, None, None


def extract_names_from_cfdi(db: SQLiteClient) -> List[Dict[str, str]]:
    """从 cfdi_institutions 表中提取机构名称

    Args:
        db: SQLite 客户端对象

    Returns:
        List[Dict[str, str]]: 机构名称列表，每个元素包含 name, source, third_party_id, country, province, city, district
    """
    query_sql = """
        SELECT registration_number, institution_name, province, city, district
        FROM cfdi_institutions
        WHERE institution_name IS NOT NULL
          AND institution_name != ''
    """
    rows = db.query(query_sql)
    result = []
    for row in rows:
        name = row["institution_name"]
        registration_number = row["registration_number"] or ""
        if name:
            result.append(
                {
                    "name": name,
                    "source": "cfdi_institutions",
                    "third_party_id": registration_number,
                    "country": "中国",
                    "province": row.get("province") or None,
                    "city": row.get("city") or None,
                    "district": row.get("district") or None,
                }
            )
    return result


def extract_names_from_ctr(db: SQLiteClient) -> List[Dict[str, str]]:
    """从 ctr_trials_details 表的 recruitment_locations 和 secondary_sponsor 字段中提取机构名称

    从 recruitment_locations 字段（JSON 数组）的每个元素中提取 institution_hospital，
    以及从 secondary_sponsor 字段（JSON 对象）中提取 institution_hospital。
    对于相同的 registration_number，确保 name 不重复。

    Args:
        db: SQLite 客户端对象

    Returns:
        List[Dict[str, str]]: 机构名称列表，每个元素包含 name, source, third_party_id, country, province, city, district
    """
    query_sql = """
        SELECT registration_number, recruitment_locations, secondary_sponsor
        FROM ctr_trials_details
        WHERE (recruitment_locations IS NOT NULL AND recruitment_locations != '')
           OR (secondary_sponsor IS NOT NULL AND secondary_sponsor != '')
    """
    rows = db.query(query_sql)
    result = []

    for row in rows:
        registration_number = row["registration_number"] or ""
        # 使用字典来存储名称和对应的地理位置信息
        names_dict = {}

        # 解析 recruitment_locations（JSON 数组）
        if row["recruitment_locations"]:
            try:
                recruitment_locations = json.loads(row["recruitment_locations"])
                if isinstance(recruitment_locations, list):
                    for location in recruitment_locations:
                        if (
                            isinstance(location, dict)
                            and "institution_hospital" in location
                        ):
                            name = location["institution_hospital"]
                            if name and name.strip():
                                name = name.strip()
                                # 存储地理位置信息
                                names_dict[name] = {
                                    "country": location.get("country") or None,
                                    "province": location.get("province") or None,
                                    "city": location.get("city") or None,
                                    "district": None,  # recruitment_locations 中没有 district
                                }
            except (json.JSONDecodeError, TypeError, KeyError):
                # 如果解析失败，跳过这条记录
                pass

        # 解析 secondary_sponsor（JSON 对象）
        if row["secondary_sponsor"]:
            try:
                secondary_sponsor = json.loads(row["secondary_sponsor"])
                if (
                    isinstance(secondary_sponsor, dict)
                    and "institution_hospital" in secondary_sponsor
                ):
                    name = secondary_sponsor["institution_hospital"]
                    if name and name.strip():
                        name = name.strip()
                        # 根据 address 解析省市区
                        address = secondary_sponsor.get("address") or ""
                        province, city, district = parse_address(address)
                        # 存储地理位置信息
                        names_dict[name] = {
                            "country": secondary_sponsor.get("country") or None,
                            "province": province
                            or secondary_sponsor.get("province")
                            or None,
                            "city": city or secondary_sponsor.get("city") or None,
                            "district": district,
                        }
            except (json.JSONDecodeError, TypeError, KeyError):
                # 如果解析失败，跳过这条记录
                pass

        # 将去重后的名称添加到结果中
        for name, location_info in names_dict.items():
            result.append(
                {
                    "name": name,
                    "source": "ctr_trials_details",
                    "third_party_id": registration_number,
                    "country": location_info["country"],
                    "province": location_info["province"],
                    "city": location_info["city"],
                    "district": location_info["district"],
                }
            )

    return result


def extract_names_from_cde(db: SQLiteClient) -> List[Dict[str, str]]:
    """从 cde_trials 表的 principal_investigator_info 和 participating_institutions_info 字段中提取机构名称

    对于相同的 registration_number，确保 name 不重复。

    Args:
        db: SQLite 客户端对象

    Returns:
        List[Dict[str, str]]: 机构名称列表，每个元素包含 name, source, third_party_id, country, province, city, district
    """
    query_sql = """
        SELECT registration_number, principal_investigator_info, participating_institutions_info
        FROM cde_trials
        WHERE (principal_investigator_info IS NOT NULL AND principal_investigator_info != '')
           OR (participating_institutions_info IS NOT NULL AND participating_institutions_info != '')
    """
    rows = db.query(query_sql)

    result = []

    for row in rows:
        registration_number = row["registration_number"] or ""
        # 使用字典来存储名称和对应的地理位置信息
        names_dict = {}

        # 解析 principal_investigator_info
        if row["principal_investigator_info"]:
            try:
                principal_info = json.loads(row["principal_investigator_info"])
                if isinstance(principal_info, list):
                    for item in principal_info:
                        if isinstance(item, dict) and "organization_name" in item:
                            org_name = item["organization_name"]
                            if org_name and org_name.strip():
                                org_name = org_name.strip()
                                # 根据 postal_address 解析省市区
                                postal_address = item.get("postal_address") or ""
                                province, city, district = parse_address(postal_address)
                                # 存储地理位置信息
                                names_dict[org_name] = {
                                    "country": "中国",
                                    "province": province,
                                    "city": city,
                                    "district": district,
                                }
            except (json.JSONDecodeError, TypeError, KeyError):
                # 如果解析失败，跳过这条记录
                pass

        # 解析 participating_institutions_info
        if row["participating_institutions_info"]:
            try:
                participating_info = json.loads(row["participating_institutions_info"])
                if isinstance(participating_info, list):
                    for item in participating_info:
                        if isinstance(item, dict) and "organization_name" in item:
                            org_name = item["organization_name"]
                            if org_name and org_name.strip():
                                org_name = org_name.strip()
                                # 直接取 region（国家）、province（省）、city（市），区为空
                                names_dict[org_name] = {
                                    "country": item.get("region") or None,
                                    "province": item.get("province") or None,
                                    "city": item.get("city") or None,
                                    "district": None,
                                }
            except (json.JSONDecodeError, TypeError, KeyError):
                # 如果解析失败，跳过这条记录
                pass

        # 将去重后的名称添加到结果中
        for name, location_info in names_dict.items():
            result.append(
                {
                    "name": name,
                    "source": "cde_trials",
                    "third_party_id": registration_number,
                    "country": location_info["country"],
                    "province": location_info["province"],
                    "city": location_info["city"],
                    "district": location_info["district"],
                }
            )

    return result


def _check_record_exists(
    db: SQLiteClient, table_name: str, source: str, third_party_id: str
) -> bool:
    """检查指定表中是否存在相同的 source 和 third_party_id 组合

    Args:
        db: SQLite 客户端对象
        table_name: 表名
        source: 数据来源
        third_party_id: 第三方ID

    Returns:
        bool: 如果存在返回 True，否则返回 False
    """
    query_sql = f"""
        SELECT COUNT(*) as count
        FROM {table_name}
        WHERE source = ? AND third_party_id = ?
    """
    try:
        rows = db.query(query_sql, (source, third_party_id))
        if rows and rows[0]["count"] > 0:
            return True
        return False
    except Exception:
        return False


def _insert_name_to_table(
    db: SQLiteClient,
    table_name: str,
    original_name: str,
    clean_name: str,
    source: str,
    third_party_id: str,
    country: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
) -> bool:
    """插入名称到指定表（如果 source 和 third_party_id 组合已存在则跳过）

    Args:
        db: SQLite 客户端对象
        table_name: 表名
        original_name: 原始名称（写入name字段）
        clean_name: 规范化后的名称（写入clean_name字段）
        source: 数据来源
        third_party_id: 第三方ID
        country: 国家
        province: 省
        city: 市
        district: 区

    Returns:
        bool: 是否成功插入（如果已存在则返回 False）
    """
    # 检查是否已存在相同的 source 和 third_party_id 组合
    if _check_record_exists(db, table_name, source, third_party_id):
        return False  # 已存在，跳过

    # 插入新记录
    insert_sql = f"""
        INSERT INTO {table_name} (name, clean_name, source, third_party_id, country, province, city, district)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """
    try:
        db.execute_and_commit(
            insert_sql,
            (
                original_name,
                clean_name,
                source,
                third_party_id,
                country,
                province,
                city,
                district,
            ),
        )
        return True
    except Exception:
        return False


def batch_insert_name_maps_by_category(
    db: SQLiteClient,
    name_records: List[Dict[str, str]],
    progress_callback=None,
) -> Dict[str, int]:
    """根据名称分类批量插入到不同的表

    Args:
        db: SQLite 客户端对象
        name_records: 机构名称记录列表，每个元素包含 name, source, third_party_id
        progress_callback: 可选的进度回调函数，每处理一条记录时调用

    Returns:
        Dict[str, int]: 各分类表的插入统计
            {
                'eng_pure': 数量,
                'cn_pure': 数量,
                'traditional': 数量,
                'cn_eng_mixed': 数量,
                'none_lang': 数量
            }
    """
    if not name_records:
        return {"eng_pure": 0, "cn_pure": 0, "traditional": 0, "cn_eng_mixed": 0, "none_lang": 0}

    # 表名映射
    table_map = {
        "eng_pure": "map_site_name_eng_pure",
        "cn_pure": "map_site_name_cn_pure",
        "traditional": "map_site_name_traditional",
        "cn_eng_mixed": "map_site_name_cn_eng_mixed",
        "none_lang": "map_site_name_none_lang",
    }

    stats = {"eng_pure": 0, "cn_pure": 0, "traditional": 0, "cn_eng_mixed": 0, "none_lang": 0}

    for record in name_records:
        name = record["name"]
        source = record["source"]
        third_party_id = record["third_party_id"]
        country = record.get("country")
        province = record.get("province")
        city = record.get("city")
        district = record.get("district")

        # 分类
        category = classify_name(name)
        table_name = table_map[category]

        # 规范化名称（用于clean_name字段）
        clean_name = normalize_name(name)

        # 插入记录
        if _insert_name_to_table(
            db,
            table_name,
            name,
            clean_name,
            source,
            third_party_id,
            country,
            province,
            city,
            district,
        ):
            stats[category] += 1

        # 更新进度条
        if progress_callback:
            progress_callback(1)

    return stats
