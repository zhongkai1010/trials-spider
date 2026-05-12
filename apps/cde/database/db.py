"""CDE 数据库初始化与表结构创建。

供 common.worker.run_with_database 使用的表创建函数在此定义。
表结构已通过 MCP sqlite-spider-cde 同步。
"""

import logging
import re

from common.database import SQLiteClient


def create_cde_accept_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建受理品种表：受理号、药品名称、药品类型、申请类型、注册分类、企业名称、承办日期。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_accept (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        acceptance_number TEXT UNIQUE,
        drug_name TEXT,
        drug_type TEXT,
        application_type TEXT,
        registration_class TEXT,
        company_name TEXT,
        acceptance_date TEXT,
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    if db.table_exists("cde_accept"):
        logger.info("  表 cde_accept 已存在")
    else:
        logger.info("  表 cde_accept 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_accept", if_not_exists=True)
        logger.info("  表 cde_accept %s", "创建成功" if table_created else "已存在，跳过创建")


def create_cde_accept_review_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建审评进度表：受理号、药品名称、药品类型、申请类型、注册分类、企业名称、承办日期。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_accept_review (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        acceptance_number TEXT,
        drug_name TEXT,
        drug_type TEXT,
        application_type TEXT,
        registration_class TEXT,
        company_name TEXT,
        acceptance_date TEXT,
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    if db.table_exists("cde_accept_review"):
        logger.info("  表 cde_accept_review 已存在")
    else:
        logger.info("  表 cde_accept_review 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_accept_review", if_not_exists=True)
        logger.info("  表 cde_accept_review %s", "创建成功" if table_created else "已存在，跳过创建")
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_accept_review_acceptance_number "
            "ON cde_accept_review(acceptance_number)"
        )
        logger.info("  索引 idx_cde_accept_review_acceptance_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_accept_review_acceptance_number 已存在或创建跳过: %s", e)


def create_cde_review_new_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建新报品种公示表。药理毒理、临床、药学、统计、临床药理、合规存 1、2 等数字。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_review_new (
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
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    if db.table_exists("cde_review_new"):
        logger.info("  表 cde_review_new 已存在")
    else:
        logger.info("  表 cde_review_new 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_review_new", if_not_exists=True)
        logger.info("  表 cde_review_new %s", "创建成功" if table_created else "已存在，跳过创建")
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_review_new_acceptance_number "
            "ON cde_review_new(acceptance_number)"
        )
        logger.info("  索引 idx_cde_review_new_acceptance_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_review_new_acceptance_number 已存在或创建跳过: %s", e)


def create_cde_review_supplement_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建补充申请公示表。药理毒理、临床、药学、统计、临床药理、合规存 1、2 等数字。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_review_supplement (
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
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    if db.table_exists("cde_review_supplement"):
        logger.info("  表 cde_review_supplement 已存在")
    else:
        logger.info("  表 cde_review_supplement 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_review_supplement", if_not_exists=True)
        logger.info("  表 cde_review_supplement %s", "创建成功" if table_created else "已存在，跳过创建")
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_acceptance_number "
            "ON cde_review_supplement(acceptance_number)"
        )
        logger.info("  索引 idx_cde_review_supplement_acceptance_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_review_supplement_acceptance_number 已存在或创建跳过: %s", e)


def create_cde_review_direct_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建直接审批公示表：受理号、药品名称、药品类型、承办日期、公示类型。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_review_direct (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        acceptance_number TEXT,
        drug_name TEXT,
        drug_type TEXT,
        acceptance_date TEXT,
        publicity_type TEXT,
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    if db.table_exists("cde_review_direct"):
        logger.info("  表 cde_review_direct 已存在")
    else:
        logger.info("  表 cde_review_direct 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_review_direct", if_not_exists=True)
        logger.info("  表 cde_review_direct %s", "创建成功" if table_created else "已存在，跳过创建")
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_review_direct_acceptance_number "
            "ON cde_review_direct(acceptance_number)"
        )
        logger.info("  索引 idx_cde_review_direct_acceptance_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_review_direct_acceptance_number 已存在或创建跳过: %s", e)


def create_cde_consultation_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建沟通交流表：申请编号、申请单位、会议类型、收到时间、当前状态。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_consultation (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        application_number TEXT,
        applicant_unit TEXT,
        meeting_type TEXT,
        received_time TEXT,
        current_status TEXT,
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    if db.table_exists("cde_consultation"):
        logger.info("  表 cde_consultation 已存在")
    else:
        logger.info("  表 cde_consultation 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_consultation", if_not_exists=True)
        logger.info("  表 cde_consultation %s", "创建成功" if table_created else "已存在，跳过创建")
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_consultation_application_number "
            "ON cde_consultation(application_number)"
        )
        logger.info("  索引 idx_cde_consultation_application_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_consultation_application_number 已存在或创建跳过: %s", e)


def create_cde_priority_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建优先审评表：受理号、药品名称、注册申请人、承办日期、申请日期、公示日期、状态、是否为罕见病药物、剂型、规格、适应症、理由。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_priority (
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
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    if db.table_exists("cde_priority"):
        logger.info("  表 cde_priority 已存在")
    else:
        logger.info("  表 cde_priority 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_priority", if_not_exists=True)
        logger.info("  表 cde_priority %s", "创建成功" if table_created else "已存在，跳过创建")
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_acceptance_number ON cde_priority(acceptance_number)"
        )
        logger.info("  索引 idx_cde_priority_acceptance_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_priority_acceptance_number 已存在或创建跳过: %s", e)


def create_cde_breakthrough_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建突破性治疗表：受理号、药品名称、注册申请人、申请日期、公示日期、公示截止日期、是否为罕见病药物、适应症、理由。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_breakthrough (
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
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    if db.table_exists("cde_breakthrough"):
        logger.info("  表 cde_breakthrough 已存在")
    else:
        logger.info("  表 cde_breakthrough 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_breakthrough", if_not_exists=True)
        logger.info("  表 cde_breakthrough %s", "创建成功" if table_created else "已存在，跳过创建")
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_breakthrough_acceptance_number "
            "ON cde_breakthrough(acceptance_number)"
        )
        logger.info("  索引 idx_cde_breakthrough_acceptance_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_breakthrough_acceptance_number 已存在或创建跳过: %s", e)


def create_cde_implicit_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建附条件批准表：受理号、药品名称、申请人名称、适应症、注册分类。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_implicit (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        acceptance_number TEXT,
        drug_name TEXT,
        applicant_name TEXT,
        indication TEXT,
        registration_class TEXT,
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    if db.table_exists("cde_implicit"):
        logger.info("  表 cde_implicit 已存在")
    else:
        logger.info("  表 cde_implicit 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_implicit", if_not_exists=True)
        logger.info("  表 cde_implicit %s", "创建成功" if table_created else "已存在，跳过创建")
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_implicit_acceptance_number ON cde_implicit(acceptance_number)"
        )
        logger.info("  索引 idx_cde_implicit_acceptance_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_implicit_acceptance_number 已存在或创建跳过: %s", e)


def create_cde_default_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建临床试验默示许可表：序号、受理号、药品名称、申请人名称、适应症、注册分类、第三方 ID。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_default (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        serial_number TEXT,
        acceptance_number TEXT,
        drug_name TEXT,
        applicant_name TEXT,
        indication TEXT,
        registration_class TEXT,
        third_party_id TEXT,
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
    """
    if db.table_exists("cde_default"):
        logger.info("  表 cde_default 已存在")
    else:
        logger.info("  表 cde_default 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_default", if_not_exists=True)
        logger.info("  表 cde_default %s", "创建成功" if table_created else "已存在，跳过创建")
    try:
        db.execute_and_commit(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_cde_default_acceptance_number "
            "ON cde_default(acceptance_number)"
        )
        logger.info("  唯一索引 idx_cde_default_acceptance_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  唯一索引 idx_cde_default_acceptance_number 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_default_serial_number ON cde_default(serial_number)"
        )
        logger.info("  索引 idx_cde_default_serial_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_default_serial_number 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit("CREATE INDEX IF NOT EXISTS idx_cde_default_drug_name ON cde_default(drug_name)")
        logger.info("  索引 idx_cde_default_drug_name 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_default_drug_name 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_default_applicant_name ON cde_default(applicant_name)"
        )
        logger.info("  索引 idx_cde_default_applicant_name 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_default_applicant_name 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit("CREATE INDEX IF NOT EXISTS idx_cde_default_indication ON cde_default(indication)")
        logger.info("  索引 idx_cde_default_indication 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_default_indication 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_default_registration_class "
            "ON cde_default(registration_class)"
        )
        logger.info("  索引 idx_cde_default_registration_class 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_default_registration_class 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_default_third_party_id ON cde_default(third_party_id)"
        )
        logger.info("  索引 idx_cde_default_third_party_id 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_default_third_party_id 已存在或创建跳过: %s", e)


def _cde_chemical_drug_ddl_has_approval_unique(table_sql: str) -> bool:
    """旧版建表在 approval_number 上带 UNIQUE，需整表迁移后才能改为普通索引。"""
    if not table_sql:
        return False
    return re.search(r"approval_number\s+TEXT\s+UNIQUE", table_sql, flags=re.IGNORECASE) is not None


def _rebuild_cde_chemical_drug_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """去掉 approval_number 的 UNIQUE 约束，并保证存在 id_code 等业务列（数据原样保留）。"""
    cols = {row["name"] for row in db.query("PRAGMA table_info(cde_chemical_drug)")}
    id_code_src = "id_code" if "id_code" in cols else "NULL"
    is_sync_src = "is_sync" if "is_sync" in cols else "0"
    is_downloaded_src = "is_downloaded" if "is_downloaded" in cols else "0"
    logger.info("  表 cde_chemical_drug 将重建以调整 approval_number 唯一约束 / 补齐 id_code 列顺序")
    create_new = """
    CREATE TABLE cde_chemical_drug__new (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_code TEXT,
        approval_number TEXT,
        active_ingredient TEXT,
        active_ingredient_en TEXT,
        drug_name TEXT,
        drug_name_en TEXT,
        product_name TEXT,
        product_name_en TEXT,
        dosage_form TEXT,
        route_of_administration TEXT,
        strength TEXT,
        is_reference_listed TEXT,
        atc_code TEXT,
        approval_date TEXT,
        marketing_authorization_holder TEXT,
        manufacturer TEXT,
        marketing_status TEXT,
        inclusion_category TEXT,
        package_insert TEXT,
        review_report TEXT,
        is_sync INTEGER NOT NULL DEFAULT 0,
        is_downloaded INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    insert_sql = f"""
    INSERT INTO cde_chemical_drug__new (
        id, id_code, approval_number, active_ingredient, active_ingredient_en,
        drug_name, drug_name_en, product_name, product_name_en,
        dosage_form, route_of_administration, strength, is_reference_listed,
        atc_code, approval_date, marketing_authorization_holder, manufacturer,
        marketing_status, inclusion_category, package_insert, review_report,
        is_sync, is_downloaded, created_at, updated_at
    )
    SELECT
        id,
        {id_code_src},
        approval_number,
        active_ingredient,
        active_ingredient_en,
        drug_name,
        drug_name_en,
        product_name,
        product_name_en,
        dosage_form,
        route_of_administration,
        strength,
        is_reference_listed,
        atc_code,
        approval_date,
        marketing_authorization_holder,
        manufacturer,
        marketing_status,
        inclusion_category,
        package_insert,
        review_report,
        {is_sync_src},
        {is_downloaded_src},
        created_at,
        updated_at
    FROM cde_chemical_drug
    """
    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute(create_new)
        db.execute(insert_sql)
        db.execute("DROP TABLE cde_chemical_drug")
        db.execute("ALTER TABLE cde_chemical_drug__new RENAME TO cde_chemical_drug")
        db.commit()
        logger.info("  表 cde_chemical_drug 重建完成")
    except Exception:
        db.rollback()
        raise


def create_cde_chemical_drug_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建中国上市化学药品目录表：id_code 唯一、活性成分、批准文号（普通索引）、持有人及同步/下载标记等。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_chemical_drug (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_code TEXT,
        approval_number TEXT,
        active_ingredient TEXT,
        active_ingredient_en TEXT,
        drug_name TEXT,
        drug_name_en TEXT,
        product_name TEXT,
        product_name_en TEXT,
        dosage_form TEXT,
        route_of_administration TEXT,
        strength TEXT,
        is_reference_listed TEXT,
        atc_code TEXT,
        approval_date TEXT,
        marketing_authorization_holder TEXT,
        manufacturer TEXT,
        marketing_status TEXT,
        inclusion_category TEXT,
        package_insert TEXT,
        review_report TEXT,
        is_sync INTEGER NOT NULL DEFAULT 0,
        is_downloaded INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
    if db.table_exists("cde_chemical_drug"):
        logger.info("  表 cde_chemical_drug 已存在")
        master_rows = db.query(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='cde_chemical_drug'"
        )
        table_sql = (master_rows[0]["sql"] if master_rows else "") or ""
        cols = {row["name"] for row in db.query("PRAGMA table_info(cde_chemical_drug)")}
        if _cde_chemical_drug_ddl_has_approval_unique(table_sql):
            _rebuild_cde_chemical_drug_table(db, logger)
            cols = {row["name"] for row in db.query("PRAGMA table_info(cde_chemical_drug)")}
        if "is_sync" not in cols:
            logger.info("  表 cde_chemical_drug 缺少 is_sync，将补充列")
            db.execute_and_commit(
                "ALTER TABLE cde_chemical_drug ADD COLUMN is_sync INTEGER NOT NULL DEFAULT 0"
            )
            cols.add("is_sync")
        if "is_downloaded" not in cols:
            logger.info("  表 cde_chemical_drug 缺少 is_downloaded，将补充列")
            db.execute_and_commit(
                "ALTER TABLE cde_chemical_drug ADD COLUMN is_downloaded INTEGER NOT NULL DEFAULT 0"
            )
            cols.add("is_downloaded")
        if "id_code" not in cols:
            logger.info("  表 cde_chemical_drug 缺少 id_code，将补充列")
            db.execute_and_commit("ALTER TABLE cde_chemical_drug ADD COLUMN id_code TEXT")
    else:
        logger.info("  表 cde_chemical_drug 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_chemical_drug", if_not_exists=True)
        logger.info("  表 cde_chemical_drug %s", "创建成功" if table_created else "已存在，跳过创建")
    try:
        db.execute_and_commit(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_cde_chemical_drug_id_code "
            "ON cde_chemical_drug(id_code)"
        )
        logger.info("  唯一索引 idx_cde_chemical_drug_id_code 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  唯一索引 idx_cde_chemical_drug_id_code 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_chemical_drug_approval_number "
            "ON cde_chemical_drug(approval_number)"
        )
        logger.info("  索引 idx_cde_chemical_drug_approval_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_chemical_drug_approval_number 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_chemical_drug_drug_name ON cde_chemical_drug(drug_name)"
        )
        logger.info("  索引 idx_cde_chemical_drug_drug_name 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_chemical_drug_drug_name 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_chemical_drug_marketing_authorization_holder "
            "ON cde_chemical_drug(marketing_authorization_holder)"
        )
        logger.info("  索引 idx_cde_chemical_drug_marketing_authorization_holder 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug(
            "  索引 idx_cde_chemical_drug_marketing_authorization_holder 已存在或创建跳过: %s", e
        )
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_chemical_drug_marketing_status "
            "ON cde_chemical_drug(marketing_status)"
        )
        logger.info("  索引 idx_cde_chemical_drug_marketing_status 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_chemical_drug_marketing_status 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_chemical_drug_inclusion_category "
            "ON cde_chemical_drug(inclusion_category)"
        )
        logger.info("  索引 idx_cde_chemical_drug_inclusion_category 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_chemical_drug_inclusion_category 已存在或创建跳过: %s", e)


# 供 common.worker.run_with_database 调用的表创建函数列表
table_creators = [
    create_cde_accept_table,
    create_cde_accept_review_table,
    create_cde_review_new_table,
    create_cde_review_supplement_table,
    create_cde_review_direct_table,
    create_cde_consultation_table,
    create_cde_priority_table,
    create_cde_breakthrough_table,
    create_cde_implicit_table,
    create_cde_default_table,
    create_cde_chemical_drug_table,
]
