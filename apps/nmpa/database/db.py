"""NMPA 数据库初始化与表结构创建。

供 common.worker.run_with_database 使用的表创建函数在此定义。
表结构已通过 MCP sqlite-spider-nmpa 同步。
"""

import logging

from common.database import SQLiteClient


def _create_table_if_not_exists(
    db: SQLiteClient, logger: logging.Logger, table_name: str, create_sql: str
) -> None:
    """通用建表辅助函数。"""
    if db.table_exists(table_name):
        logger.info("  表 %s 已存在", table_name)
        return
    logger.info("  表 %s 不存在，将创建", table_name)
    table_created = db.initialize_table(create_sql, table_name, if_not_exists=True)
    if table_created:
        logger.info("  表 %s 创建成功", table_name)
    else:
        logger.info("  表 %s 已存在，跳过创建", table_name)


def _create_index_if_not_exists(
    db: SQLiteClient, logger: logging.Logger, index_sql: str, index_name: str
) -> None:
    """创建索引（如已存在则跳过）。"""
    try:
        db.execute_and_commit(index_sql)
        logger.info("  索引 %s 创建成功", index_name)
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_nmpa_accepted_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建受理品种表：受理号、药品名称、药品类型、申请类型、注册分类、企业名称、承办日期。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS nmpa_accepted (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        acceptance_number TEXT,
        drug_name TEXT,
        drug_type TEXT,
        application_type TEXT,
        registration_class TEXT,
        company_name TEXT,
        acceptance_date TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    _create_table_if_not_exists(db, logger, "nmpa_accepted", create_sql)
    _create_index_if_not_exists(
        db,
        logger,
        "CREATE INDEX IF NOT EXISTS idx_nmpa_accepted_acceptance_number ON nmpa_accepted(acceptance_number)",
        "idx_nmpa_accepted_acceptance_number",
    )


def create_nmpa_review_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建审评进度表：受理号、药品名称、药品类型、申请类型、注册分类、企业名称、承办日期。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS nmpa_review (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        acceptance_number TEXT,
        drug_name TEXT,
        drug_type TEXT,
        application_type TEXT,
        registration_class TEXT,
        company_name TEXT,
        acceptance_date TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    _create_table_if_not_exists(db, logger, "nmpa_review", create_sql)
    _create_index_if_not_exists(
        db,
        logger,
        "CREATE INDEX IF NOT EXISTS idx_nmpa_review_acceptance_number ON nmpa_review(acceptance_number)",
        "idx_nmpa_review_acceptance_number",
    )


def create_nmpa_publicity_new_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建新报品种公示表。药理毒理、临床、药学、统计、临床药理、合规存 1、2 等数字。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS nmpa_publicity_new (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        acceptance_number TEXT,
        drug_name TEXT,
        center_entry_time TEXT,
        review_status TEXT,
        pharmacology_toxicology TEXT,
        clinical TEXT,
        pharmacy TEXT,
        statistics TEXT,
        clinical_pharmacology TEXT,
        compliance TEXT,
        remark TEXT,
        review_task_class TEXT,
        publicity_type TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    _create_table_if_not_exists(db, logger, "nmpa_publicity_new", create_sql)
    _create_index_if_not_exists(
        db,
        logger,
        "CREATE INDEX IF NOT EXISTS idx_nmpa_publicity_new_acceptance_number ON nmpa_publicity_new(acceptance_number)",
        "idx_nmpa_publicity_new_acceptance_number",
    )


def create_nmpa_publicity_supplement_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建补充申请公示表。药理毒理、临床、药学、统计、临床药理、合规存 1、2 等数字。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS nmpa_publicity_supplement (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        acceptance_number TEXT,
        drug_name TEXT,
        task_start_time TEXT,
        review_status TEXT,
        pharmacology_toxicology TEXT,
        clinical TEXT,
        pharmacy TEXT,
        statistics TEXT,
        clinical_pharmacology TEXT,
        compliance TEXT,
        remark TEXT,
        publicity_type TEXT,
        review_department TEXT,
        type TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    _create_table_if_not_exists(db, logger, "nmpa_publicity_supplement", create_sql)
    _create_index_if_not_exists(
        db,
        logger,
        "CREATE INDEX IF NOT EXISTS idx_nmpa_publicity_supplement_acceptance_number ON nmpa_publicity_supplement(acceptance_number)",
        "idx_nmpa_publicity_supplement_acceptance_number",
    )


def create_nmpa_publicity_direct_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建直接审批公示表：受理号、药品名称、药品类型、承办日期、公示类型。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS nmpa_publicity_direct (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        acceptance_number TEXT,
        drug_name TEXT,
        drug_type TEXT,
        acceptance_date TEXT,
        publicity_type TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    _create_table_if_not_exists(db, logger, "nmpa_publicity_direct", create_sql)
    _create_index_if_not_exists(
        db,
        logger,
        "CREATE INDEX IF NOT EXISTS idx_nmpa_publicity_direct_acceptance_number ON nmpa_publicity_direct(acceptance_number)",
        "idx_nmpa_publicity_direct_acceptance_number",
    )


def create_nmpa_consultation_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建沟通交流表：申请编号、申请单位、会议类型、收到时间、当前状态。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS nmpa_consultation (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        application_number TEXT,
        applicant_unit TEXT,
        meeting_type TEXT,
        received_time TEXT,
        current_status TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    _create_table_if_not_exists(db, logger, "nmpa_consultation", create_sql)
    _create_index_if_not_exists(
        db,
        logger,
        "CREATE INDEX IF NOT EXISTS idx_nmpa_consultation_application_number ON nmpa_consultation(application_number)",
        "idx_nmpa_consultation_application_number",
    )


def create_nmpa_priority_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建优先审评表：受理号、药品名称、注册申请人、承办日期、申请日期、公示日期、状态、是否为罕见病药物、剂型、规格、适应症、理由。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS nmpa_priority (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        acceptance_number TEXT,
        drug_name TEXT,
        registrant TEXT,
        acceptance_date TEXT,
        application_date TEXT,
        publicity_date TEXT,
        status TEXT,
        is_rare_disease TEXT,
        dosage_form TEXT,
        specification TEXT,
        indication TEXT,
        reason TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    _create_table_if_not_exists(db, logger, "nmpa_priority", create_sql)
    _create_index_if_not_exists(
        db,
        logger,
        "CREATE INDEX IF NOT EXISTS idx_nmpa_priority_acceptance_number ON nmpa_priority(acceptance_number)",
        "idx_nmpa_priority_acceptance_number",
    )


def create_nmpa_breakthrough_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建突破性治疗表：受理号、药品名称、注册申请人、申请日期、公示日期、公示截止日期、是否为罕见病药物、适应症、理由。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS nmpa_breakthrough (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        acceptance_number TEXT,
        drug_name TEXT,
        registrant TEXT,
        application_date TEXT,
        publicity_date TEXT,
        publicity_deadline TEXT,
        is_rare_disease TEXT,
        indication TEXT,
        reason TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    _create_table_if_not_exists(db, logger, "nmpa_breakthrough", create_sql)
    _create_index_if_not_exists(
        db,
        logger,
        "CREATE INDEX IF NOT EXISTS idx_nmpa_breakthrough_acceptance_number ON nmpa_breakthrough(acceptance_number)",
        "idx_nmpa_breakthrough_acceptance_number",
    )


def create_nmpa_implicit_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建附条件批准表：受理号、药品名称、申请人名称、适应症、注册分类。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS nmpa_implicit (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        acceptance_number TEXT,
        drug_name TEXT,
        applicant_name TEXT,
        indication TEXT,
        registration_class TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    _create_table_if_not_exists(db, logger, "nmpa_implicit", create_sql)
    _create_index_if_not_exists(
        db,
        logger,
        "CREATE INDEX IF NOT EXISTS idx_nmpa_implicit_acceptance_number ON nmpa_implicit(acceptance_number)",
        "idx_nmpa_implicit_acceptance_number",
    )


# 供 common.worker.run_with_database 调用的表创建函数列表
table_creators = [
    create_nmpa_accepted_table,
    create_nmpa_review_table,
    create_nmpa_publicity_new_table,
    create_nmpa_publicity_supplement_table,
    create_nmpa_publicity_direct_table,
    create_nmpa_consultation_table,
    create_nmpa_priority_table,
    create_nmpa_breakthrough_table,
    create_nmpa_implicit_table,
]
