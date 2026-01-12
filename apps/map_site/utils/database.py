"""
数据库操作模块（SOP 站点名称映射版）

提供站点名称映射相关的数据库操作功能。
"""

import json
from typing import Dict, List

from common.sqlite import SQLiteClient

from utils.utils import classify_name, normalize_name


def extract_names_from_cfdi(db: SQLiteClient) -> List[Dict[str, str]]:
    """从 cfdi_institutions 表中提取机构名称

    Args:
        db: SQLite 客户端对象

    Returns:
        List[Dict[str, str]]: 机构名称列表，每个元素包含 name, source, third_party_id
    """
    query_sql = """
        SELECT registration_number, institution_name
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
        List[Dict[str, str]]: 机构名称列表，每个元素包含 name, source, third_party_id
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
        # 使用 set 来去重，确保同一个 registration_number 下的 name 不重复
        names_set = set()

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
                                names_set.add(name)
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
                        names_set.add(name)
            except (json.JSONDecodeError, TypeError, KeyError):
                # 如果解析失败，跳过这条记录
                pass

        # 将去重后的名称添加到结果中
        for name in names_set:
            result.append(
                {
                    "name": name,
                    "source": "ctr_trials_details",
                    "third_party_id": registration_number,
                }
            )

    return result


def extract_names_from_cde(db: SQLiteClient) -> List[Dict[str, str]]:
    """从 cde_trials 表的 principal_investigator_info 和 participating_institutions_info 字段中提取机构名称

    对于相同的 registration_number，确保 name 不重复。

    Args:
        db: SQLite 客户端对象

    Returns:
        List[Dict[str, str]]: 机构名称列表，每个元素包含 name, source, third_party_id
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
        # 使用 set 来去重，确保同一个 registration_number 下的 name 不重复
        names_set = set()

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
                                names_set.add(org_name)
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
                                names_set.add(org_name)
            except (json.JSONDecodeError, TypeError, KeyError):
                # 如果解析失败，跳过这条记录
                pass

        # 将去重后的名称添加到结果中
        for name in names_set:
            result.append(
                {
                    "name": name,
                    "source": "cde_trials",
                    "third_party_id": registration_number,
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
    name_alias_json: str,
    source: str,
    third_party_id: str,
) -> bool:
    """插入名称到指定表（如果 source 和 third_party_id 组合已存在则跳过）

    Args:
        db: SQLite 客户端对象
        table_name: 表名
        original_name: 原始名称（写入name字段）
        clean_name: 规范化后的名称（写入clean_name字段）
        name_alias_json: name_alias的JSON字符串
        source: 数据来源
        third_party_id: 第三方ID

    Returns:
        bool: 是否成功插入（如果已存在则返回 False）
    """
    # 检查是否已存在相同的 source 和 third_party_id 组合
    if _check_record_exists(db, table_name, source, third_party_id):
        return False  # 已存在，跳过

    # 插入新记录
    insert_sql = f"""
        INSERT INTO {table_name} (name, clean_name, name_alias, source, third_party_id)
        VALUES (?, ?, ?, ?, ?)
    """
    try:
        db.execute_and_commit(
            insert_sql,
            (original_name, clean_name, name_alias_json, source, third_party_id),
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
                'cn_eng_mixed': 数量,
                'none_lang': 数量
            }
    """
    if not name_records:
        return {"eng_pure": 0, "cn_pure": 0, "cn_eng_mixed": 0, "none_lang": 0}

    # 表名映射
    table_map = {
        "eng_pure": "map_site_name_eng_pure",
        "cn_pure": "map_site_name_cn_pure",
        "cn_eng_mixed": "map_site_name_cn_eng_mixed",
        "none_lang": "map_site_name_none_lang",
    }

    stats = {"eng_pure": 0, "cn_pure": 0, "cn_eng_mixed": 0, "none_lang": 0}

    for record in name_records:
        name = record["name"]
        source = record["source"]
        third_party_id = record["third_party_id"]

        # 分类
        category = classify_name(name)
        table_name = table_map[category]

        # 规范化名称（用于clean_name字段）
        clean_name = normalize_name(name)

        # name_alias 保留原始内容，存储为 JSON 数组格式
        name_alias_json = json.dumps([name], ensure_ascii=False)

        # 插入记录
        if _insert_name_to_table(
            db, table_name, name, clean_name, name_alias_json, source, third_party_id
        ):
            stats[category] += 1

        # 更新进度条
        if progress_callback:
            progress_callback(1)

    return stats
