"""CFDI 数据库基础：初始化及建表。

注意：本模块不使用外键约束，所有表之间通过业务逻辑维护数据一致性。
表结构初始化由 common.worker.run_with_database 调用 common.database.initialize_database_and_table。
"""

import logging

from common.database import SQLiteClient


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
        is_deleted INTEGER DEFAULT 0,
        is_update INTEGER DEFAULT 0,
        is_parsed INTEGER DEFAULT 0,
        is_sync INTEGER NOT NULL DEFAULT 0,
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

    # 创建索引
    for index_sql, index_name in [
        (
            "CREATE INDEX IF NOT EXISTS idx_cfdi_institutions_institution_name "
            "ON cfdi_institutions(institution_name)",
            "idx_cfdi_institutions_institution_name",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_cfdi_institutions_province ON cfdi_institutions(province)",
            "idx_cfdi_institutions_province",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_cfdi_institutions_is_parsed ON cfdi_institutions(is_parsed)",
            "idx_cfdi_institutions_is_parsed",
        ),
    ]:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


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
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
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

    # 创建索引
    for index_sql, index_name in [
        (
            "CREATE INDEX IF NOT EXISTS idx_cfdi_investigators_registration_number "
            "ON cfdi_investigators(registration_number)",
            "idx_cfdi_investigators_registration_number",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_cfdi_investigators_principal_investigator "
            "ON cfdi_investigators(principal_investigator)",
            "idx_cfdi_investigators_principal_investigator",
        ),
    ]:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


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
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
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

    # 创建索引
    for index_sql, index_name in [
        (
            "CREATE INDEX IF NOT EXISTS idx_cfdi_inspections_registration_number "
            "ON cfdi_inspections(registration_number)",
            "idx_cfdi_inspections_registration_number",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_cfdi_inspections_inspection_date "
            "ON cfdi_inspections(inspection_date)",
            "idx_cfdi_inspections_inspection_date",
        ),
    ]:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_cfdi_institution_changes_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cfdi_institution_changes 数据表（如果不存在）

    cfdi_institutions 变更记录表。固定字段：registration_number、原路径文件、比较路径文件、
    来源时间、比较时间；另含 institution_name、institution_level、address 等字段的新值、旧值列。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cfdi_institution_changes"

    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cfdi_institution_changes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        registration_number TEXT NOT NULL,
        original_path_file TEXT,
        compare_path_file TEXT,
        source_time TEXT,
        compare_time TEXT,
        institution_name_old TEXT,
        institution_name_new TEXT,
        institution_level_old TEXT,
        institution_level_new TEXT,
        address_old TEXT,
        address_new TEXT,
        other_address_old TEXT,
        other_address_new TEXT,
        contact_person_old TEXT,
        contact_person_new TEXT,
        contact_info_old TEXT,
        contact_info_new TEXT,
        first_registration_time_old TEXT,
        first_registration_time_new TEXT,
        registration_time_old TEXT,
        registration_time_new TEXT,
        registration_status_old TEXT,
        registration_status_new TEXT,
        registered_specialty_and_principal_investigator_old TEXT,
        registered_specialty_and_principal_investigator_new TEXT,
        supervision_inspection_info_old TEXT,
        supervision_inspection_info_new TEXT,
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """
    table_created = db.initialize_table(create_table_sql, table_name, if_not_exists=True)

    if table_created:
        logger.info("  表 %s 创建成功", table_name)
    else:
        logger.info("  表 %s 已存在，跳过创建", table_name)

    table_exists_after = db.table_exists(table_name)
    if table_exists_after:
        logger.info("  表 %s 验证成功，已存在", table_name)
    else:
        logger.error("  表 %s 验证失败，表不存在", table_name)

    # 创建唯一索引（用于 ON CONFLICT 去重）
    create_unique_index_sql = """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_cfdi_institution_changes_unique
    ON cfdi_institution_changes (registration_number, source_time, compare_time)
    """
    try:
        db.execute(create_unique_index_sql)
        db.commit()
        logger.info("  唯一索引 idx_cfdi_institution_changes_unique 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  唯一索引已存在或创建跳过: %s", e)

    # 创建普通索引
    for index_sql, index_name in [
        (
            "CREATE INDEX IF NOT EXISTS idx_cfdi_institution_changes_registration_number "
            "ON cfdi_institution_changes(registration_number)",
            "idx_cfdi_institution_changes_registration_number",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_cfdi_institution_changes_source_time "
            "ON cfdi_institution_changes(source_time)",
            "idx_cfdi_institution_changes_source_time",
        ),
    ]:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


# 供 common.worker.run_with_database 使用的表创建函数列表
table_creators = [
    create_cfdi_institutions_table,
    create_cfdi_investigators_table,
    create_cfdi_inspections_table,
    create_cfdi_institution_changes_table,
]
