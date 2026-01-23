"""CFDI 数据库基础：初始化及建表。"""

import logging
import sqlite3
from pathlib import Path

from common.sqlite import DatabaseConfig, SQLiteClient


def create_cfdi_institutions_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cfdi_institutions 数据表（如果不存在）

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cfdi_institutions"

    # 检查表是否已存在
    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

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
        is_manual INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """
    table_created = db.initialize_table(create_table_sql, table_name, if_not_exists=True)

    # 记录表创建结果
    if table_created:
        logger.info("  表 %s 创建成功", table_name)
    else:
        logger.info("  表 %s 已存在，跳过创建", table_name)

    # 验证表是否存在
    table_exists_after = db.table_exists(table_name)
    if table_exists_after:
        logger.info("  表 %s 验证成功，已存在", table_name)
    else:
        logger.error("  表 %s 验证失败，表不存在", table_name)


def create_cfdi_investigators_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cfdi_investigators 数据表（如果不存在）

    用于存储注册专业和主要研究者的明细数据。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cfdi_investigators"

    # 检查表是否已存在
    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cfdi_investigators (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        registration_number TEXT NOT NULL,
        institution_name TEXT,
        specialty_name TEXT NOT NULL,
        principal_investigator TEXT NOT NULL,
        title TEXT,
        registration_time TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (registration_number) REFERENCES cfdi_institutions(registration_number),
        UNIQUE(registration_number, specialty_name, principal_investigator)
    )
    """
    table_created = db.initialize_table(create_table_sql, table_name, if_not_exists=True)

    # 记录表创建结果
    if table_created:
        logger.info("  表 %s 创建成功", table_name)
    else:
        logger.info("  表 %s 已存在，跳过创建", table_name)

    # 验证表是否存在
    table_exists_after = db.table_exists(table_name)
    if table_exists_after:
        logger.info("  表 %s 验证成功，已存在", table_name)
    else:
        logger.error("  表 %s 验证失败，表不存在", table_name)


def create_cfdi_inspections_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cfdi_inspections 数据表（如果不存在）

    用于存储监督检查信息的明细数据。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cfdi_inspections"

    # 检查表是否已存在
    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cfdi_inspections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        registration_number TEXT NOT NULL,
        institution_name TEXT,
        inspection_date TEXT NOT NULL,
        inspection_category TEXT,
        inspection_result TEXT,
        handling_status TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (registration_number) REFERENCES cfdi_institutions(registration_number),
        UNIQUE(registration_number, inspection_date, inspection_category)
    )
    """
    table_created = db.initialize_table(create_table_sql, table_name, if_not_exists=True)

    # 记录表创建结果
    if table_created:
        logger.info("  表 %s 创建成功", table_name)
    else:
        logger.info("  表 %s 已存在，跳过创建", table_name)

    # 验证表是否存在
    table_exists_after = db.table_exists(table_name)
    if table_exists_after:
        logger.info("  表 %s 验证成功，已存在", table_name)
    else:
        logger.error("  表 %s 验证失败，表不存在", table_name)


def create_cfdi_institution_cancellations_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cfdi_institution_cancellations 数据表（如果不存在）

    用于存储机构注销记录。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cfdi_institution_cancellations"

    # 检查表是否已存在
    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cfdi_institution_cancellations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        registration_number TEXT NOT NULL,
        institution_name TEXT,
        executed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (registration_number) REFERENCES cfdi_institutions(registration_number)
    )
    """
    table_created = db.initialize_table(create_table_sql, table_name, if_not_exists=True)

    # 记录表创建结果
    if table_created:
        logger.info("  表 %s 创建成功", table_name)
    else:
        logger.info("  表 %s 已存在，跳过创建", table_name)

    # 验证表是否存在
    table_exists_after = db.table_exists(table_name)
    if table_exists_after:
        logger.info("  表 %s 验证成功，已存在", table_name)
    else:
        logger.error("  表 %s 验证失败，表不存在", table_name)


def initialize_database_and_table(
    logger: logging.Logger,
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

    # 检查数据库文件是否已存在
    database_file_exists = database_path.exists()
    if database_file_exists:
        logger.info("  数据库文件已存在: %s", database_path_str)
    else:
        logger.info("  数据库文件不存在，将创建: %s", database_path_str)

    # 创建数据库连接并初始化表结构（如果不存在）
    try:
        config = DatabaseConfig(
            use_wal_mode=use_wal_mode,
            create_if_not_exists=create_if_not_exists,
        )
        db = SQLiteClient(database_path_str, config)
        logger.info("  数据库连接初始化成功")

        # 记录 WAL 模式状态
        if use_wal_mode:
            logger.info("  WAL 模式已启用")
        else:
            logger.info("  WAL 模式未启用")

        # 创建表（如果不存在）
        logger.info("  开始初始化数据库表结构")
        create_cfdi_institutions_table(db, logger)
        create_cfdi_investigators_table(db, logger)
        create_cfdi_inspections_table(db, logger)
        create_cfdi_institution_cancellations_table(db, logger)
        logger.info("  数据库表结构初始化完成")

        db.close()
        logger.info("  数据库连接已关闭")
    except (sqlite3.OperationalError, sqlite3.DatabaseError, OSError, ValueError) as e:
        error_msg = f"数据库初始化失败: {e}"
        logger.error(error_msg)
        raise RuntimeError(error_msg) from e

    return database_path_str
