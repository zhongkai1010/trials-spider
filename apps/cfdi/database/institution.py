"""cfdi_institutions 表：数据库操作函数。"""

import sqlite3
from typing import Any, Dict, List, Optional, Tuple

from common.sqlite import SQLiteClient
from database.inspection import sync_inspections_from_json
from database.investigator import sync_investigators_from_json
from utils.address import parse_address


def parse_address_from_db(address: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """解析地址，提取省市区信息（数据库模块内部使用）

    Args:
        address: 地址字符串

    Returns:
        Tuple[Optional[str], Optional[str], Optional[str]]: (省, 市, 区)
    """
    return parse_address(address)


def cfdi_institution_exists(db: SQLiteClient, registration_number: str) -> bool:
    """检查 cfdi_institutions 表中数据是否存在（根据 registration_number）

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号

    Returns:
        bool: 如果数据存在返回 True，否则返回 False
    """
    query_sql = "SELECT 1 FROM cfdi_institutions WHERE registration_number = ? LIMIT 1"
    result = db.execute(query_sql, (registration_number,))
    return result.fetchone() is not None


def insert_or_update_cfdi_institution(db: SQLiteClient, data: Dict) -> bool:
    """向 cfdi_institutions 表插入或更新数据

    如果备案号已存在，则更新数据；否则插入新数据。

    Args:
        db: SQLite 客户端对象
        data: 数据字典，包含机构信息

    Returns:
        bool: 如果插入了新数据返回 True，如果更新了数据返回 False

    Raises:
        sqlite3.Error: 如果数据库操作失败
    """
    registration_number = data.get("recordNo", "").strip()
    if not registration_number:
        raise ValueError("备案号不能为空")

    institution_name = data.get("compName", "").strip()
    address = data.get("address", "").strip()
    contact_person = data.get("linkMan", "").strip()
    contact_info = data.get("linkTel", "").strip()
    registration_status = str(data.get("recordStatus", "")).strip()
    company_id = str(data.get("companyId", "")).strip()

    # 解析地址，提取省市区
    province, city, district = parse_address(address)

    # 检查数据是否已存在
    exists = cfdi_institution_exists(db, registration_number)

    if exists:
        # 更新数据
        update_sql = """
        UPDATE cfdi_institutions
        SET institution_name = ?,
            address = ?,
            province = ?,
            city = ?,
            district = ?,
            contact_person = ?,
            contact_info = ?,
            registration_status = ?,
            companyId = ?,
            is_download = 0,
            updated_at = CURRENT_TIMESTAMP
        WHERE registration_number = ?
        """
        db.execute_and_commit(
            update_sql,
            (
                institution_name,
                address,
                province,
                city,
                district,
                contact_person,
                contact_info,
                registration_status,
                company_id,
                registration_number,
            ),
        )
        return False
    else:
        # 插入新数据
        insert_sql = """
        INSERT INTO cfdi_institutions (
            registration_number,
            institution_name,
            address,
            province,
            city,
            district,
            contact_person,
            contact_info,
            registration_status,
            companyId,
            is_download,
            is_manual
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0)
        """
        db.execute_and_commit(
            insert_sql,
            (
                registration_number,
                institution_name,
                address,
                province,
                city,
                district,
                contact_person,
                contact_info,
                registration_status,
                company_id,
            ),
        )
        return True


def batch_insert_or_update_cfdi_institutions(
    db: SQLiteClient, data_list: List[Dict]
) -> tuple[int, int]:
    """批量插入或更新 cfdi_institutions 表数据

    使用事务批量处理多条数据，大幅提升写入性能。

    Args:
        db: SQLite 客户端对象
        data_list: 数据字典列表

    Returns:
        tuple: (插入数量, 更新数量)

    Raises:
        sqlite3.Error: 如果数据库操作失败
    """
    if not data_list:
        return 0, 0

    insert_count = 0
    update_count = 0

    # 使用事务批量处理
    db.conn.execute("BEGIN TRANSACTION")

    try:
        for data in data_list:
            registration_number = data.get("recordNo", "").strip()
            if not registration_number:
                continue

            institution_name = data.get("compName", "").strip()
            address = data.get("address", "").strip()
            contact_person = data.get("linkMan", "").strip()
            contact_info = data.get("linkTel", "").strip()
            registration_status = str(data.get("recordStatus", "")).strip()
            company_id = str(data.get("companyId", "")).strip()

            # 解析地址，提取省市区
            province, city, district = parse_address(address)

            # 检查数据是否已存在
            exists = cfdi_institution_exists(db, registration_number)

            if exists:
                # 更新数据
                update_sql = """
                UPDATE cfdi_institutions
                SET institution_name = ?,
                    address = ?,
                    province = ?,
                    city = ?,
                    district = ?,
                    contact_person = ?,
                    contact_info = ?,
                    registration_status = ?,
                    companyId = ?,
                    is_download = 0,
                    updated_at = CURRENT_TIMESTAMP
                WHERE registration_number = ?
                """
                db.cursor.execute(
                    update_sql,
                    (
                        institution_name,
                        address,
                        province,
                        city,
                        district,
                        contact_person,
                        contact_info,
                        registration_status,
                        company_id,
                        registration_number,
                    ),
                )
                update_count += 1
            else:
                # 插入新数据
                insert_sql = """
                INSERT INTO cfdi_institutions (
                    registration_number,
                    institution_name,
                    address,
                    province,
                    city,
                    district,
                    contact_person,
                    contact_info,
                    registration_status,
                    companyId,
                    is_download,
                    is_manual
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0)
                """
                db.cursor.execute(
                    insert_sql,
                    (
                        registration_number,
                        institution_name,
                        address,
                        province,
                        city,
                        district,
                        contact_person,
                        contact_info,
                        registration_status,
                        company_id,
                    ),
                )
                insert_count += 1

        # 提交事务
        db.conn.commit()

    except sqlite3.Error as e:
        # 回滚事务
        db.conn.rollback()
        raise e

    return insert_count, update_count


# ==================== 查询函数 ====================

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
    """查询 province 为空字符串的记录（排除 is_manual = 1 的记录）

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
      AND (is_manual IS NULL OR is_manual != 1)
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
    is_manual: Optional[int] = None,
) -> None:
    """更新机构的省市区信息

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号
        province: 省份
        city: 城市
        district: 区县
        is_manual: 是否手动更新（0=自动，1=手动），如果为 None 则不更新此字段
    """
    # 构建更新字段
    update_fields = [
        "province = ?",
        "city = ?",
        "district = ?",
        "updated_at = CURRENT_TIMESTAMP",
    ]
    update_values: List[Any] = [
        province or "",
        city or "",
        district or "",
    ]

    # 如果指定了 is_manual，则添加到更新字段中
    if is_manual is not None:
        update_fields.insert(-1, "is_manual = ?")  # 插入到 updated_at 之前
        update_values.append(is_manual)

    update_values.append(registration_number)

    update_sql = f"""
    UPDATE cfdi_institutions
    SET {", ".join(update_fields)}
    WHERE registration_number = ?
    """
    db.execute_and_commit(update_sql, tuple(update_values))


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

    # 获取机构名称（从 data 中获取，如果没有则从数据库查询）
    institution_name = data.get("institution_name", "")
    if not institution_name:
        # 从数据库查询机构名称
        query_sql = "SELECT institution_name FROM cfdi_institutions WHERE registration_number = ? LIMIT 1"
        result = db.execute(query_sql, (registration_number,))
        row = result.fetchone()
        if row:
            institution_name = row[0] or ""

    # 如果更新了 registered_specialty_and_principal_investigator 字段，同步更新明细表
    if "registered_specialty_and_principal_investigator" in data:
        json_data = data.get("registered_specialty_and_principal_investigator")
        try:
            sync_investigators_from_json(db, registration_number, institution_name, json_data)
        except Exception as e:
            # 记录错误但不中断主流程
            import logging
            logger = logging.getLogger(__name__)
            logger.warning(f"同步研究者明细数据失败: registration_number={registration_number}, error={e}")

    # 如果更新了 supervision_inspection_info 字段，同步更新明细表
    if "supervision_inspection_info" in data:
        json_data = data.get("supervision_inspection_info")
        try:
            sync_inspections_from_json(db, registration_number, institution_name, json_data)
        except Exception as e:
            # 记录错误但不中断主流程
            import logging
            logger = logging.getLogger(__name__)
            logger.warning(f"同步监督检查明细数据失败: registration_number={registration_number}, error={e}")


# ==================== 下载相关查询函数 ====================

def get_cfdi_institutions_undownloaded_count(db: SQLiteClient) -> int:
    """获取 cfdi_institutions 表中未下载的机构数据总数（is_download = 0）

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 未下载的数据总数
    """
    query_sql = """
    SELECT COUNT(*) 
    FROM cfdi_institutions 
    WHERE is_download = 0 AND companyId IS NOT NULL AND companyId != ''
    """
    result = db.execute(query_sql)
    row = result.fetchone()
    return row[0] if row else 0


def get_cfdi_institutions_undownloaded_count_drug(db: SQLiteClient) -> int:
    """获取药物临床试验机构备案未下载的数据总数（is_download = 0，registration_number 包含"药临床机构备"）

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 未下载的药物数据总数
    """
    query_sql = """
    SELECT COUNT(*) 
    FROM cfdi_institutions 
    WHERE is_download = 0 
      AND companyId IS NOT NULL 
      AND companyId != ''
      AND registration_number LIKE '%药临床机构备%'
    """
    result = db.execute(query_sql)
    row = result.fetchone()
    return row[0] if row else 0


def get_cfdi_institutions_undownloaded_count_medical_device(db: SQLiteClient) -> int:
    """获取医疗器械临床试验机构备案未下载的数据总数（is_download = 0，registration_number 包含"械临机构备"）

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 未下载的医疗器械数据总数
    """
    query_sql = """
    SELECT COUNT(*) 
    FROM cfdi_institutions 
    WHERE is_download = 0 
      AND companyId IS NOT NULL 
      AND companyId != ''
      AND registration_number LIKE '%械临机构备%'
    """
    result = db.execute(query_sql)
    row = result.fetchone()
    return row[0] if row else 0


def get_cfdi_institutions_undownloaded_data_drug(
    db: SQLiteClient, limit: Optional[int] = None, offset: int = 0
) -> List[Tuple[str, str]]:
    """获取药物临床试验机构备案未下载的数据（is_download = 0，registration_number 包含"药临床机构备"），支持分页

    Args:
        db: SQLite 客户端对象
        limit: 每页数量限制，如果为 None 则返回所有数据
        offset: 偏移量，从第几条开始

    Returns:
        List[Tuple[str, str]]: 列表，每个元素为 (registration_number, companyId) 元组
    """
    if limit is not None:
        query_sql = """
        SELECT registration_number, companyId 
        FROM cfdi_institutions 
        WHERE is_download = 0 
          AND companyId IS NOT NULL 
          AND companyId != ''
          AND registration_number LIKE '%药临床机构备%'
        ORDER BY registration_number
        LIMIT ? OFFSET ?
        """
        result = db.execute(query_sql, (limit, offset))
    else:
        query_sql = """
        SELECT registration_number, companyId 
        FROM cfdi_institutions 
        WHERE is_download = 0 
          AND companyId IS NOT NULL 
          AND companyId != ''
          AND registration_number LIKE '%药临床机构备%'
        ORDER BY registration_number
        """
        result = db.execute(query_sql)

    rows = result.fetchall()
    return [(row[0], row[1]) for row in rows]


def get_cfdi_institutions_undownloaded_data_medical_device(
    db: SQLiteClient, limit: Optional[int] = None, offset: int = 0
) -> List[Tuple[str, str]]:
    """获取医疗器械临床试验机构备案未下载的数据（is_download = 0，registration_number 包含"械临机构备"），支持分页

    Args:
        db: SQLite 客户端对象
        limit: 每页数量限制，如果为 None 则返回所有数据
        offset: 偏移量，从第几条开始

    Returns:
        List[Tuple[str, str]]: 列表，每个元素为 (registration_number, companyId) 元组
    """
    if limit is not None:
        query_sql = """
        SELECT registration_number, companyId 
        FROM cfdi_institutions 
        WHERE is_download = 0 
          AND companyId IS NOT NULL 
          AND companyId != ''
          AND registration_number LIKE '%械临机构备%'
        ORDER BY registration_number
        LIMIT ? OFFSET ?
        """
        result = db.execute(query_sql, (limit, offset))
    else:
        query_sql = """
        SELECT registration_number, companyId 
        FROM cfdi_institutions 
        WHERE is_download = 0 
          AND companyId IS NOT NULL 
          AND companyId != ''
          AND registration_number LIKE '%械临机构备%'
        ORDER BY registration_number
        """
        result = db.execute(query_sql)

    rows = result.fetchall()
    return [(row[0], row[1]) for row in rows]


def update_cfdi_institution_is_download(
    db: SQLiteClient, registration_number: str, is_download: int = 1
) -> None:
    """更新 cfdi_institutions 表的 is_download 字段

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号
        is_download: 是否已下载（0=未下载，1=已下载），默认为 1
    """
    update_sql = """
    UPDATE cfdi_institutions 
    SET is_download = ? 
    WHERE registration_number = ?
    """
    db.execute_and_commit(update_sql, (is_download, registration_number))


def batch_update_cfdi_institutions_is_download(
    db: SQLiteClient, registration_numbers: List[str], is_download: int = 1
) -> int:
    """批量更新 cfdi_institutions 表的 is_download 字段

    Args:
        db: SQLite 客户端对象
        registration_numbers: 备案号列表
        is_download: 是否已下载（0=未下载，1=已下载），默认为 1

    Returns:
        int: 成功更新的记录数
    """
    if not registration_numbers:
        return 0

    # 使用事务批量更新
    db.conn.execute("BEGIN TRANSACTION")
    try:
        update_sql = """
        UPDATE cfdi_institutions 
        SET is_download = ? 
        WHERE registration_number = ?
        """
        updated_count = 0
        for registration_number in registration_numbers:
            db.cursor.execute(update_sql, (is_download, registration_number))
            updated_count += db.cursor.rowcount
        db.conn.commit()
        return updated_count
    except Exception:
        db.conn.rollback()
        raise
