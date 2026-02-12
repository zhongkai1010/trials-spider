"""cfdi_institutions 表：数据库操作函数。"""

import sqlite3
from typing import Any, Dict, List, Optional, Tuple

from common.address import parse_address
from common.database import SQLiteClient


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


def batch_insert_cfdi_institutions(db: SQLiteClient, data_list: List[Dict]) -> tuple[int, int]:
    """批量插入 cfdi_institutions 表数据

    根据 registration_number 判断是否新增：如果 registration_number 已存在则跳过，否则插入。
    只执行新增操作，不更新已存在的记录。

    Args:
        db: SQLite 客户端对象
        data_list: 数据字典列表

    Returns:
        tuple: (插入数量, 跳过数量) - 跳过数量表示 registration_number 已存在的记录数

    Raises:
        sqlite3.Error: 如果数据库操作失败
    """
    if not data_list:
        return 0, 0

    insert_count = 0
    skip_count = 0

    # 使用 INSERT ... ON CONFLICT DO NOTHING，只插入新数据，已存在的跳过
    insert_sql = """
    INSERT INTO cfdi_institutions (
        registration_number,
        institution_name,
        address,
        contact_person,
        contact_info,
        registration_status,
        companyId,
        is_download,
        is_manual,
        is_deleted,
        is_update
    ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, 0, 0)
    ON CONFLICT(registration_number) DO NOTHING
    """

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

            # 执行插入（如果已存在则跳过）
            db.cursor.execute(
                insert_sql,
                (
                    registration_number,
                    institution_name,
                    address,
                    contact_person,
                    contact_info,
                    registration_status,
                    company_id,
                ),
            )

            # 根据 rowcount 判断是否插入成功（rowcount > 0 表示插入，= 0 表示跳过）
            if db.cursor.rowcount > 0:
                insert_count += 1
            else:
                skip_count += 1

        # 提交事务
        db.conn.commit()

    except sqlite3.Error as e:
        # 回滚事务
        db.conn.rollback()
        raise e

    return insert_count, skip_count


# ==================== 查询函数 ====================


def get_all_registration_numbers(db: SQLiteClient) -> List[str]:
    """查询 cfdi_institutions 中所有备案号

    Args:
        db: SQLite 客户端对象

    Returns:
        List[str]: 备案号列表
    """
    query_sql = """
    SELECT registration_number
    FROM cfdi_institutions
    WHERE registration_number IS NOT NULL
      AND registration_number != ''
    """
    result = db.execute(query_sql)
    rows = result.fetchall()
    return [row[0] for row in rows if row[0]]


def get_institution_address_info(db: SQLiteClient, registration_number: str) -> Optional[dict]:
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
    """查询所有有地址的记录（排除 is_manual = 1 的记录，且 is_parsed = 1）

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
      AND is_parsed = 1
    """
    return db.query(query_sql)


def get_institutions_without_province(db: SQLiteClient) -> list[dict]:
    """查询 province 为空字符串的记录（排除 is_manual = 1 的记录，且 is_parsed = 1）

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
      AND is_parsed = 1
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
      AND (is_manual IS NULL OR is_manual != 1)
    """
    return db.query(query_sql)


def get_area_info_by_district(db: SQLiteClient, district: str) -> Optional[dict]:
    """从 trials_areas 表查询省市区信息

    Args:
        db: SQLite 客户端对象
        district: 区县名称

    Returns:
        dict | None: 包含 province, city, district 的字典，如果不存在返回 None
    """
    query_sql = """
    SELECT province, city, district
    FROM trials_areas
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


def update_cfdi_institution_data(db: SQLiteClient, registration_number: str, data: dict) -> None:
    """更新 cfdi_institutions 表的数据字段

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号
        data: 数据字典，包含要更新的字段
    """
    # 构建更新字段
    update_fields = []
    update_values = []

    # 可更新的字段列表（不含 province、city、district，省市区由其他逻辑维护）
    # 注意：is_manual、is_update 不在列表中，保持原有数据不被修改
    updatable_fields = [
        "institution_name",
        "institution_level",
        "address",
        "other_address",
        "contact_person",
        "contact_info",
        "first_registration_time",
        "registration_time",
        "registration_status",
        "registered_specialty_and_principal_investigator",
        "supervision_inspection_info",
        "is_parsed",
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


def mark_institutions_deleted_by_registration_numbers(db: SQLiteClient, registration_numbers: List[str]) -> int:
    """将指定 registration_number 列表中的记录标记为已删除（is_deleted=1）

    Args:
        db: SQLite 客户端对象
        registration_numbers: 备案号列表

    Returns:
        int: 实际更新的记录数
    """
    if not registration_numbers:
        return 0
    batch_size = 500
    total = 0
    for i in range(0, len(registration_numbers), batch_size):
        batch = registration_numbers[i : i + batch_size]
        placeholders = ",".join("?" * len(batch))
        update_sql = f"""
        UPDATE cfdi_institutions
        SET is_deleted = 1, updated_at = CURRENT_TIMESTAMP
        WHERE registration_number IN ({placeholders})
        """
        db.cursor.execute(update_sql, tuple(batch))
        total += db.cursor.rowcount
    db.conn.commit()
    return total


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
      AND (is_deleted IS NULL OR is_deleted != 1)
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
      AND (is_deleted IS NULL OR is_deleted != 1)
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
        limit: 每页数量限制，如果为 None 则返回所有数据（可选）
        offset: 偏移量，从第几条开始，默认为 0

    Returns:
        List[Tuple[str, str]]: 列表，每个元素为 (registration_number, companyId) 元组
    """
    query_sql = """
    SELECT registration_number, companyId 
    FROM cfdi_institutions 
    WHERE is_download = 0 
      AND companyId IS NOT NULL 
      AND companyId != ''
      AND registration_number LIKE '%药临床机构备%'
      AND (is_deleted IS NULL OR is_deleted != 1)
    ORDER BY registration_number
    """

    if limit is not None:
        query_sql += " LIMIT ? OFFSET ?"
        result = db.execute(query_sql, (limit, offset))
    elif offset > 0:
        query_sql += " LIMIT -1 OFFSET ?"
        result = db.execute(query_sql, (offset,))
    else:
        result = db.execute(query_sql)

    rows = result.fetchall()
    return [(row[0], row[1]) for row in rows]


def get_cfdi_institutions_undownloaded_data_medical_device(
    db: SQLiteClient, limit: Optional[int] = None, offset: int = 0
) -> List[Tuple[str, str]]:
    """获取医疗器械临床试验机构备案未下载的数据（is_download = 0，registration_number 包含"械临机构备"），支持分页

    Args:
        db: SQLite 客户端对象
        limit: 每页数量限制，如果为 None 则返回所有数据（可选）
        offset: 偏移量，从第几条开始，默认为 0

    Returns:
        List[Tuple[str, str]]: 列表，每个元素为 (registration_number, companyId) 元组
    """
    query_sql = """
    SELECT registration_number, companyId 
    FROM cfdi_institutions 
    WHERE is_download = 0 
      AND companyId IS NOT NULL 
      AND companyId != ''
      AND registration_number LIKE '%械临机构备%'
      AND (is_deleted IS NULL OR is_deleted != 1)
    ORDER BY registration_number
    """

    if limit is not None:
        query_sql += " LIMIT ? OFFSET ?"
        result = db.execute(query_sql, (limit, offset))
    elif offset > 0:
        query_sql += " LIMIT -1 OFFSET ?"
        result = db.execute(query_sql, (offset,))
    else:
        result = db.execute(query_sql)

    rows = result.fetchall()
    return [(row[0], row[1]) for row in rows]


def update_cfdi_institution_is_download(db: SQLiteClient, registration_number: str, is_download: int = 1) -> None:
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


def update_all_cfdi_institutions_is_download(db: SQLiteClient, is_download: int = 0) -> int:
    """批量更新所有 cfdi_institutions 记录的 is_download 字段

    Args:
        db: SQLite 客户端对象
        is_download: 是否已下载（0=未下载，1=已下载），默认为 0

    Returns:
        int: 实际更新的记录数
    """
    update_sql = """
    UPDATE cfdi_institutions 
    SET is_download = ?, updated_at = CURRENT_TIMESTAMP
    """
    db.cursor.execute(update_sql, (is_download,))
    db.conn.commit()
    return db.cursor.rowcount


# ==================== 更新相关查询函数 ====================


def get_cfdi_institutions_unupdated_count(db: SQLiteClient) -> int:
    """获取 cfdi_institutions 表中未更新的机构数据总数（is_update = 0 & is_deleted = 0）

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 未更新的数据总数
    """
    query_sql = """
    SELECT COUNT(*) 
    FROM cfdi_institutions 
    WHERE is_update = 0 
      AND (is_deleted IS NULL OR is_deleted != 1)
      AND companyId IS NOT NULL 
      AND companyId != ''
    """
    result = db.execute(query_sql)
    row = result.fetchone()
    return row[0] if row else 0


def get_cfdi_institutions_unupdated_count_drug(db: SQLiteClient) -> int:
    """获取药物临床试验机构备案未更新的数据总数（is_update = 0 & is_deleted = 0，registration_number 包含"药临床机构备"）

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 未更新的药物数据总数
    """
    query_sql = """
    SELECT COUNT(*) 
    FROM cfdi_institutions 
    WHERE is_update = 0 
      AND (is_deleted IS NULL OR is_deleted != 1)
      AND companyId IS NOT NULL 
      AND companyId != ''
      AND registration_number LIKE '%药临床机构备%'
    """
    result = db.execute(query_sql)
    row = result.fetchone()
    return row[0] if row else 0


def get_cfdi_institutions_unupdated_count_medical_device(db: SQLiteClient) -> int:
    """获取医疗器械临床试验机构备案未更新的数据总数（is_update = 0 & is_deleted = 0，registration_number 包含"械临机构备"）

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 未更新的医疗器械数据总数
    """
    query_sql = """
    SELECT COUNT(*) 
    FROM cfdi_institutions 
    WHERE is_update = 0 
      AND (is_deleted IS NULL OR is_deleted != 1)
      AND companyId IS NOT NULL 
      AND companyId != ''
      AND registration_number LIKE '%械临机构备%'
    """
    result = db.execute(query_sql)
    row = result.fetchone()
    return row[0] if row else 0


def get_cfdi_institutions_not_updated_not_deleted_count(db: SQLiteClient) -> int:
    """获取 cfdi_institutions 表中未更新且未删除的数据总数（is_update = 0 且 is_deleted = 0）

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 未更新且未删除的数据总数
    """
    query_sql = """
    SELECT COUNT(*)
    FROM cfdi_institutions
    WHERE is_update = 0
      AND (is_deleted IS NULL OR is_deleted = 0)
    """
    result = db.execute(query_sql)
    row = result.fetchone()
    return row[0] if row else 0


def get_institution_for_change_compare(db: SQLiteClient, registration_number: str) -> Optional[dict]:
    """按 registration_number 查询机构，返回变更比较所需字段及 updated_at。

    用于与解析出的 HTML 数据比对，有差异时写入 cfdi_institution_changes。
    source_time 取本记录的 updated_at（仅日期），compare_time 取当前日期。

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号

    Returns:
        包含 institution_name、institution_level、address 等及 updated_at 的字典，不存在则 None
    """
    query_sql = """
    SELECT
        institution_name, institution_level, address, other_address,
        contact_person, contact_info, first_registration_time, registration_time,
        registration_status, registered_specialty_and_principal_investigator,
        supervision_inspection_info, updated_at
    FROM cfdi_institutions
    WHERE registration_number = ?
    LIMIT 1
    """
    rows = db.query(query_sql, (registration_number,))
    return rows[0] if rows else None


def get_cfdi_institutions_unupdated_data_drug(
    db: SQLiteClient, limit: Optional[int] = None, offset: int = 0
) -> List[Tuple[str, str]]:
    """获取药物临床试验机构备案未更新的数据（is_update = 0 & is_deleted = 0，registration_number 包含"药临床机构备"），支持分页

    Args:
        db: SQLite 客户端对象
        limit: 每页数量限制，如果为 None 则返回所有数据（可选）
        offset: 偏移量，从第几条开始，默认为 0

    Returns:
        List[Tuple[str, str]]: 列表，每个元素为 (registration_number, companyId) 元组
    """
    query_sql = """
    SELECT registration_number, companyId 
    FROM cfdi_institutions 
    WHERE is_update = 0 
      AND (is_deleted IS NULL OR is_deleted != 1)
      AND companyId IS NOT NULL 
      AND companyId != ''
      AND registration_number LIKE '%药临床机构备%'
    ORDER BY registration_number
    """

    if limit is not None:
        query_sql += " LIMIT ? OFFSET ?"
        result = db.execute(query_sql, (limit, offset))
    elif offset > 0:
        query_sql += " LIMIT -1 OFFSET ?"
        result = db.execute(query_sql, (offset,))
    else:
        result = db.execute(query_sql)

    rows = result.fetchall()
    return [(row[0], row[1]) for row in rows]


def get_cfdi_institutions_unupdated_data_medical_device(
    db: SQLiteClient, limit: Optional[int] = None, offset: int = 0
) -> List[Tuple[str, str]]:
    """获取医疗器械临床试验机构备案未更新的数据（is_update = 0 & is_deleted = 0，registration_number 包含"械临机构备"），支持分页

    Args:
        db: SQLite 客户端对象
        limit: 每页数量限制，如果为 None 则返回所有数据（可选）
        offset: 偏移量，从第几条开始，默认为 0

    Returns:
        List[Tuple[str, str]]: 列表，每个元素为 (registration_number, companyId) 元组
    """
    query_sql = """
    SELECT registration_number, companyId 
    FROM cfdi_institutions 
    WHERE is_update = 0 
      AND (is_deleted IS NULL OR is_deleted != 1)
      AND companyId IS NOT NULL 
      AND companyId != ''
      AND registration_number LIKE '%械临机构备%'
    ORDER BY registration_number
    """

    if limit is not None:
        query_sql += " LIMIT ? OFFSET ?"
        result = db.execute(query_sql, (limit, offset))
    elif offset > 0:
        query_sql += " LIMIT -1 OFFSET ?"
        result = db.execute(query_sql, (offset,))
    else:
        result = db.execute(query_sql)

    rows = result.fetchall()
    return [(row[0], row[1]) for row in rows]


def update_cfdi_institution_is_update(db: SQLiteClient, registration_number: str, is_update: int = 1) -> None:
    """更新 cfdi_institutions 表的 is_update 字段

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号
        is_update: 是否已更新（0=未更新，1=已更新），默认为 1
    """
    update_sql = """
    UPDATE cfdi_institutions 
    SET is_update = ?, updated_at = CURRENT_TIMESTAMP
    WHERE registration_number = ?
    """
    db.execute_and_commit(update_sql, (is_update, registration_number))


def update_cfdi_institution_is_parsed(db: SQLiteClient, registration_number: str, is_parsed: int = 1) -> None:
    """更新 cfdi_institutions 表的 is_parsed 字段

    Args:
        db: SQLite 客户端对象
        registration_number: 备案号
        is_parsed: 是否已解析（0=未解析，1=已解析），默认为 1
    """
    update_sql = """
    UPDATE cfdi_institutions 
    SET is_parsed = ?, updated_at = CURRENT_TIMESTAMP
    WHERE registration_number = ?
    """
    db.execute_and_commit(update_sql, (is_parsed, registration_number))


def reset_all_institutions_is_update(db: SQLiteClient) -> int:
    """重置所有记录的 is_update 和 is_parsed 字段为 0（排除已删除的记录）

    Args:
        db: SQLite 客户端对象

    Returns:
        int: 更新的记录数
    """
    update_sql = """
    UPDATE cfdi_institutions 
    SET is_update = 0, is_parsed = 0, updated_at = CURRENT_TIMESTAMP
    WHERE is_deleted IS NULL OR is_deleted != 1
    """
    db.execute_and_commit(update_sql)
    # 获取更新的记录数
    result = db.execute("SELECT changes()")
    row = result.fetchone()
    return row[0] if row else 0
