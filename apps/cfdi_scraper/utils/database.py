"""
数据库操作模块（CFDI 版）

封装 CFDI 数据库操作函数，供 apps/cfdi_scraper 使用。
"""

import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cpca

from common.sqlite import DatabaseConfig, SQLiteClient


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


def create_cfdi_institutions_table(db: SQLiteClient) -> None:
    """创建 cfdi_institutions 数据表（如果不存在）

    Args:
        db: SQLite 客户端对象
    """
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cfdi_institutions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        registration_number TEXT UNIQUE,
        institution_name TEXT,
        institution_level TEXT,
        address TEXT,
        province TEXT,
        city TEXT,
        district TEXT,
        other_address TEXT,
        contact_person TEXT,
        contact_info TEXT,
        first_registration_time TEXT,
        registration_time TEXT,
        registration_status TEXT,
        registered_specialty_and_principal_investigator TEXT,
        supervision_inspection_info TEXT,
        companyId TEXT,
        is_download INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """
    db.initialize_table(create_table_sql, "cfdi_institutions", if_not_exists=True)

    # 检查并添加新字段（如果表已存在但缺少这些字段）
    try:
        # 检查表是否存在
        if db.table_exists("cfdi_institutions"):
            # 获取现有列
            columns_info = db.query("PRAGMA table_info(cfdi_institutions)")
            existing_columns = {col["name"] for col in columns_info}

            # 添加缺失的字段
            if "province" not in existing_columns:
                db.execute_and_commit(
                    "ALTER TABLE cfdi_institutions ADD COLUMN province TEXT"
                )
            if "city" not in existing_columns:
                db.execute_and_commit(
                    "ALTER TABLE cfdi_institutions ADD COLUMN city TEXT"
                )
            if "district" not in existing_columns:
                db.execute_and_commit(
                    "ALTER TABLE cfdi_institutions ADD COLUMN district TEXT"
                )
    except sqlite3.Error:
        # 如果添加字段失败（可能字段已存在），忽略错误
        pass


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


def initialize_database_and_table(
    logger,
    database_path: Path,
    create_if_not_exists: bool = True,
    use_wal_mode: bool = True,
) -> str:
    """初始化数据库和表结构

    Args:
        logger: 日志对象
        database_path: 数据库文件路径
        create_if_not_exists: 如果数据库不存在是否创建
        use_wal_mode: 是否启用 WAL 模式

    Returns:
        str: 数据库路径字符串

    Raises:
        RuntimeError: 如果数据库初始化失败
    """
    database_path_str = str(database_path)

    # 确保数据库文件的父目录存在
    database_path.parent.mkdir(parents=True, exist_ok=True)

    # 创建数据库连接并初始化表结构（如果不存在）
    try:
        config = DatabaseConfig(
            use_wal_mode=use_wal_mode,
            create_if_not_exists=create_if_not_exists,
        )
        db = SQLiteClient(database_path_str, config)
        logger.info("数据库连接初始化完成")

        # 创建表（如果不存在）
        create_cfdi_institutions_table(db)
        logger.info("数据库表结构初始化完成")
        db.close()
    except (sqlite3.OperationalError, sqlite3.DatabaseError, OSError, ValueError) as e:
        error_msg = f"数据库初始化失败: {e}"
        logger.error(error_msg)
        raise RuntimeError(error_msg) from e

    return database_path_str
