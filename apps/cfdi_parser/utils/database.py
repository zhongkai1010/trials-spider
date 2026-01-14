"""
数据库操作模块（CFDI 解析版）

封装 CFDI 数据库操作函数，供 apps/cfdi_parser 使用。
"""

from typing import Optional

from common.sqlite import SQLiteClient


def get_institution_address_info(
    db: SQLiteClient, registration_number: str
) -> Optional[dict]:
    """查询机构的地址和省市区信息

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号

    Returns:
        dict | None: 包含 address, province, city, district, is_manual 的字典，如果不存在返回 None
    """
    query_sql = """
    SELECT address, province, city, district, is_manual
    FROM cfdi_institutions
    WHERE registration_number = ?
    LIMIT 1
    """
    rows = db.query(query_sql, (registration_number,))
    return rows[0] if rows else None


def get_all_institutions_with_address(db: SQLiteClient) -> list[dict]:
    """查询所有有地址的记录（排除 is_manual = 1 的记录）

    Args:
        db: SQLite 客户端对象

    Returns:
        list[dict]: 包含 registration_number 和 address 的记录列表
    """
    query_sql = """
    SELECT registration_number, address
    FROM cfdi_institutions
    WHERE address IS NOT NULL AND address != ''
      AND (is_manual IS NULL OR is_manual != 1)
    """
    return db.query(query_sql)


def get_institutions_without_province(db: SQLiteClient) -> list[dict]:
    """查询 province 为空字符串的记录

    Args:
        db: SQLite 客户端对象

    Returns:
        list[dict]: 包含 registration_number, institution_name, address, other_address 的记录列表
    """
    query_sql = """
    SELECT registration_number, institution_name, address, other_address
    FROM cfdi_institutions
    WHERE (province IS NULL OR province = '')
      AND (institution_name IS NOT NULL AND institution_name != '')
      AND (address IS NOT NULL AND address != '')
    """
    return db.query(query_sql)


def get_institutions_without_city_or_district(db: SQLiteClient) -> list[dict]:
    """查询 province、city 或 district 为空字符串的记录

    Args:
        db: SQLite 客户端对象

    Returns:
        list[dict]: 包含 registration_number 和 address 的记录列表
    """
    query_sql = """
    SELECT registration_number, address
    FROM cfdi_institutions
    WHERE (province IS NULL OR province = '' OR city IS NULL OR city = '' OR district IS NULL OR district = '')
      AND (address IS NOT NULL AND address != '')
    """
    return db.query(query_sql)


def get_area_info_by_district(db: SQLiteClient, district: str) -> Optional[dict]:
    """从 map_areas 表查询省市区信息

    Args:
        db: SQLite 客户端对象
        district: 区县名称

    Returns:
        dict | None: 包含 province, city, district 的字典，如果不存在返回 None
    """
    query_sql = """
    SELECT province, city, district
    FROM map_areas
    WHERE district = ?
    LIMIT 1
    """
    rows = db.query(query_sql, (district,))
    return rows[0] if rows else None


def update_institution_province_city_district(
    db: SQLiteClient,
    registration_number: str,
    province: str,
    city: str,
    district: str,
) -> None:
    """更新机构的省市区信息

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号
        province: 省份
        city: 城市
        district: 区县
    """
    update_sql = """
    UPDATE cfdi_institutions
    SET province = ?,
        city = ?,
        district = ?,
        updated_at = CURRENT_TIMESTAMP
    WHERE registration_number = ?
    """
    db.execute_and_commit(
        update_sql,
        (
            province or "",
            city or "",
            district or "",
            registration_number,
        ),
    )


def update_cfdi_institution_data(
    db: SQLiteClient, registration_number: str, data: dict
) -> None:
    """更新 cfdi_institutions 表的数据字段

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号
        data: 数据字典，包含要更新的字段
    """
    # 构建更新字段
    update_fields = []
    update_values = []

    # 可更新的字段列表
    updatable_fields = [
        "institution_name",
        "institution_level",
        "address",
        "province",
        "city",
        "district",
        "other_address",
        "contact_person",
        "contact_info",
        "first_registration_time",
        "registration_time",
        "registration_status",
        "registered_specialty_and_principal_investigator",
        "supervision_inspection_info",
        "is_manual",
    ]

    for field in updatable_fields:
        if field in data:
            update_fields.append(f"{field} = ?")
            update_values.append(data[field])

    if not update_fields:
        return  # 没有要更新的字段

    # 添加 updated_at
    update_fields.append("updated_at = CURRENT_TIMESTAMP")
    update_values.append(registration_number)

    update_sql = f"""
    UPDATE cfdi_institutions 
    SET {", ".join(update_fields)}
    WHERE registration_number = ?
    """
    db.execute_and_commit(update_sql, tuple(update_values))
