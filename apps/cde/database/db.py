"""CDE 数据库初始化与表结构创建。

供 common.worker.run_with_database 使用的表创建函数在此定义。
表结构已通过 MCP sqlite-spider-cde 同步。
"""

import logging
import re
import sqlite3

from common.database import SQLiteClient


def create_cde_accept_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建受理品种表。

    列含 acceptid_code（API acceptidCODE）、受理号、药品名称、药品类型、申请类型、注册分类、企业名称、承办日期。
    受理号不设唯一约束；acceptid_code 由唯一索引约束；受理号建普通索引。
    """
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_accept (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        acceptid_code TEXT,  -- CDE 受理侧编码（API acceptidCODE）
        acceptance_number TEXT,  -- 受理号
        drug_name TEXT,  -- 药品名称
        drug_type TEXT,  -- 药品类型
        application_type TEXT,  -- 申请类型
        registration_class TEXT,  -- 注册分类
        company_name TEXT,  -- 企业名称
        acceptance_date TEXT,  -- 承办日期
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP  -- 更新时间
    )
    """
    if db.table_exists("cde_accept"):
        logger.info("  表 cde_accept 已存在")
    else:
        logger.info("  表 cde_accept 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_accept", if_not_exists=True)
        logger.info("  表 cde_accept %s", "创建成功" if table_created else "已存在，跳过创建")
    try:
        db.execute_and_commit(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cde_accept_acceptid_code ON cde_accept(acceptid_code)"
        )
        logger.info("  索引 uq_cde_accept_acceptid_code 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 uq_cde_accept_acceptid_code 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_accept_acceptance_number ON cde_accept(acceptance_number)"
        )
        logger.info("  索引 idx_cde_accept_acceptance_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_accept_acceptance_number 已存在或创建跳过: %s", e)


def create_cde_accept_review_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建审评进度表。

    列含 acceptid_code（API acceptidCODE）、受理号、药品名称、药品类型、申请类型、注册分类、企业名称、承办日期。
    acceptid_code 唯一索引；其余列各建普通索引（含 is_sync 与审计时间列）。
    """
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_accept_review (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        acceptid_code TEXT,  -- CDE 受理侧编码（API acceptidCODE）
        acceptance_number TEXT,  -- 受理号
        drug_name TEXT,  -- 药品名称
        drug_type TEXT,  -- 药品类型
        application_type TEXT,  -- 申请类型
        registration_class TEXT,  -- 注册分类
        company_name TEXT,  -- 企业名称
        acceptance_date TEXT,  -- 承办日期
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP  -- 更新时间
    )
    """
    if db.table_exists("cde_accept_review"):
        logger.info("  表 cde_accept_review 已存在")
    else:
        logger.info("  表 cde_accept_review 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_accept_review", if_not_exists=True)
        logger.info("  表 cde_accept_review %s", "创建成功" if table_created else "已存在，跳过创建")
    review_indexes: list[tuple[str, str]] = [
        (
            "uq_cde_accept_review_acceptid_code",
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cde_accept_review_acceptid_code "
            "ON cde_accept_review(acceptid_code)",
        ),
        (
            "idx_cde_accept_review_acceptance_number",
            "CREATE INDEX IF NOT EXISTS idx_cde_accept_review_acceptance_number "
            "ON cde_accept_review(acceptance_number)",
        ),
        (
            "idx_cde_accept_review_drug_name",
            "CREATE INDEX IF NOT EXISTS idx_cde_accept_review_drug_name ON cde_accept_review(drug_name)",
        ),
        (
            "idx_cde_accept_review_drug_type",
            "CREATE INDEX IF NOT EXISTS idx_cde_accept_review_drug_type ON cde_accept_review(drug_type)",
        ),
        (
            "idx_cde_accept_review_application_type",
            "CREATE INDEX IF NOT EXISTS idx_cde_accept_review_application_type ON cde_accept_review(application_type)",
        ),
        (
            "idx_cde_accept_review_registration_class",
            "CREATE INDEX IF NOT EXISTS idx_cde_accept_review_registration_class "
            "ON cde_accept_review(registration_class)",
        ),
        (
            "idx_cde_accept_review_company_name",
            "CREATE INDEX IF NOT EXISTS idx_cde_accept_review_company_name ON cde_accept_review(company_name)",
        ),
        (
            "idx_cde_accept_review_acceptance_date",
            "CREATE INDEX IF NOT EXISTS idx_cde_accept_review_acceptance_date ON cde_accept_review(acceptance_date)",
        ),
        (
            "idx_cde_accept_review_is_sync",
            "CREATE INDEX IF NOT EXISTS idx_cde_accept_review_is_sync ON cde_accept_review(is_sync)",
        ),
        (
            "idx_cde_accept_review_created_at",
            "CREATE INDEX IF NOT EXISTS idx_cde_accept_review_created_at ON cde_accept_review(created_at)",
        ),
        (
            "idx_cde_accept_review_updated_at",
            "CREATE INDEX IF NOT EXISTS idx_cde_accept_review_updated_at ON cde_accept_review(updated_at)",
        ),
    ]
    for index_name, index_sql in review_indexes:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_cde_review_new_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建新报品种公示表。药理毒理、临床、药学、统计、临床药理、合规存 1、2 等数字。

    业务维度字段含公示类型、审评任务分类、类别（``category``）；受理号建唯一索引，
    其余常用筛选列建普通索引。旧库会删除已废弃的 ``idx_cde_review_new_acceptance_number``、
    ``uq_cde_review_new_natural`` 后重建为上述策略。
    """
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_review_new (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        acceptance_number TEXT,  -- 受理号
        drug_name TEXT,  -- 药品名称
        center_entry_time TEXT,  -- 进入中心时间
        review_status TEXT,  -- 审评状态
        pharmacology_toxicology TEXT,  -- 药理毒理（进度码）
        clinical TEXT,  -- 临床（进度码）
        pharmacy TEXT,  -- 药学（进度码）
        statistics TEXT,  -- 统计（进度码）
        clinical_pharmacology TEXT,  -- 临床药理（进度码）
        compliance TEXT,  -- 合规（进度码）
        remark TEXT,  -- 备注
        publicity_type TEXT,  -- 公示类型
        review_task_class TEXT,  -- 审评任务分类
        category TEXT,  -- 类别
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP  -- 更新时间
    )
    """
    # region 1. 建表与补齐 category 列
    if db.table_exists("cde_review_new"):
        logger.info("  表 cde_review_new 已存在")
        cols = {row["name"] for row in db.query("PRAGMA table_info(cde_review_new)")}
        if "category" not in cols:
            logger.info("  表 cde_review_new 缺少 category（类别），将补充列")
            db.execute_and_commit("ALTER TABLE cde_review_new ADD COLUMN category TEXT")
        for legacy_index in ("idx_cde_review_new_acceptance_number", "uq_cde_review_new_natural"):
            try:
                db.execute_and_commit(f"DROP INDEX IF EXISTS {legacy_index}")
                logger.info("  已删除旧索引 %s（若存在）", legacy_index)
            except Exception as e:  # noqa: BLE001
                logger.debug("  删除旧索引 %s 跳过: %s", legacy_index, e)
    else:
        logger.info("  表 cde_review_new 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_review_new", if_not_exists=True)
        logger.info("  表 cde_review_new %s", "创建成功" if table_created else "已存在，跳过创建")
    # endregion

    # region 2. 受理号唯一索引及各列查询索引
    review_new_indexes = [
        (
            "uq_cde_review_new_acceptance_number",
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cde_review_new_acceptance_number "
            "ON cde_review_new(acceptance_number)",
        ),
        (
            "idx_cde_review_new_publicity_type",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_new_publicity_type ON cde_review_new(publicity_type)",
        ),
        (
            "idx_cde_review_new_review_task_class",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_new_review_task_class ON cde_review_new(review_task_class)",
        ),
        (
            "idx_cde_review_new_category",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_new_category ON cde_review_new(category)",
        ),
        (
            "idx_cde_review_new_drug_name",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_new_drug_name ON cde_review_new(drug_name)",
        ),
        (
            "idx_cde_review_new_review_status",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_new_review_status ON cde_review_new(review_status)",
        ),
        (
            "idx_cde_review_new_is_sync",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_new_is_sync ON cde_review_new(is_sync)",
        ),
        (
            "idx_cde_review_new_center_entry_time",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_new_center_entry_time ON cde_review_new(center_entry_time)",
        ),
    ]
    for index_name, index_sql in review_new_indexes:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.warning("  索引 %s 创建失败（若存在重复受理号需先清洗数据）: %s", index_name, e)
    # endregion


def create_cde_review_supplement_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建补充申请公示表。药理毒理、临床、药学、统计、临床药理、合规存 1、2 等数字。

    维度字段：公示类型、审评部门、``review_branch``（化药/中药下综合或专业）、``type``（药品类型或占位）。
    受理号建唯一索引；其余业务列建普通索引。启动时会删除旧的 ``idx_cde_review_supplement_acceptance_number``、
    ``uq_cde_review_supplement_natural``（若存在）后按新策略重建。
    """
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_review_supplement (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        acceptance_number TEXT,  -- 受理号
        drug_name TEXT,  -- 药品名称
        task_start_time TEXT,  -- 任务启动时间
        review_status TEXT,  -- 审评状态
        pharmacology_toxicology TEXT,  -- 药理毒理（进度码）
        clinical TEXT,  -- 临床（进度码）
        pharmacy TEXT,  -- 药学（进度码）
        statistics TEXT,  -- 统计（进度码）
        clinical_pharmacology TEXT,  -- 临床药理（进度码）
        compliance TEXT,  -- 合规（进度码）
        remark TEXT,  -- 备注
        publicity_type TEXT,  -- 公示类型
        review_department TEXT,  -- 审评部
        review_branch TEXT,  -- 类别：综合或专业（化药/中药补充资料）；其它公示类型为空
        type TEXT,  -- 类型（与页面维度一致：综合/专业或生物制品药品类型等）
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP  -- 更新时间
    )
    """
    # region 1. 建表与补齐 review_branch
    if db.table_exists("cde_review_supplement"):
        logger.info("  表 cde_review_supplement 已存在")
        cols = {row["name"] for row in db.query("PRAGMA table_info(cde_review_supplement)")}
        if "review_branch" not in cols:
            logger.info("  表 cde_review_supplement 缺少 review_branch（综合/专业），将补充列")
            db.execute_and_commit("ALTER TABLE cde_review_supplement ADD COLUMN review_branch TEXT")
    else:
        logger.info("  表 cde_review_supplement 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_review_supplement", if_not_exists=True)
        logger.info("  表 cde_review_supplement %s", "创建成功" if table_created else "已存在，跳过创建")
    # endregion

    # region 2. 受理号唯一索引；其余列普通索引（与旧自然键索引互斥时先 DROP）
    if db.table_exists("cde_review_supplement"):
        for legacy_index in (
            "idx_cde_review_supplement_acceptance_number",
            "uq_cde_review_supplement_natural",
        ):
            try:
                db.execute_and_commit(f"DROP INDEX IF EXISTS {legacy_index}")
                logger.info("  已删除旧索引 %s（若存在）", legacy_index)
            except Exception as e:  # noqa: BLE001
                logger.debug("  删除旧索引 %s 跳过: %s", legacy_index, e)

    supplement_indexes = [
        (
            "uq_cde_review_supplement_acceptance_number",
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cde_review_supplement_acceptance_number "
            "ON cde_review_supplement(acceptance_number)",
        ),
        (
            "idx_cde_review_supplement_publicity_type",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_publicity_type "
            "ON cde_review_supplement(publicity_type)",
        ),
        (
            "idx_cde_review_supplement_review_department",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_review_department "
            "ON cde_review_supplement(review_department)",
        ),
        (
            "idx_cde_review_supplement_review_branch",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_review_branch "
            "ON cde_review_supplement(review_branch)",
        ),
        (
            "idx_cde_review_supplement_type",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_type ON cde_review_supplement(type)",
        ),
        (
            "idx_cde_review_supplement_drug_name",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_drug_name ON cde_review_supplement(drug_name)",
        ),
        (
            "idx_cde_review_supplement_task_start_time",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_task_start_time "
            "ON cde_review_supplement(task_start_time)",
        ),
        (
            "idx_cde_review_supplement_review_status",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_review_status "
            "ON cde_review_supplement(review_status)",
        ),
        (
            "idx_cde_review_supplement_is_sync",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_is_sync ON cde_review_supplement(is_sync)",
        ),
        (
            "idx_cde_review_supplement_remark",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_remark ON cde_review_supplement(remark)",
        ),
        (
            "idx_cde_review_supplement_pharmacology_toxicology",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_pharmacology_toxicology "
            "ON cde_review_supplement(pharmacology_toxicology)",
        ),
        (
            "idx_cde_review_supplement_clinical",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_clinical ON cde_review_supplement(clinical)",
        ),
        (
            "idx_cde_review_supplement_pharmacy",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_pharmacy ON cde_review_supplement(pharmacy)",
        ),
        (
            "idx_cde_review_supplement_statistics",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_statistics ON cde_review_supplement(statistics)",
        ),
        (
            "idx_cde_review_supplement_clinical_pharmacology",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_clinical_pharmacology "
            "ON cde_review_supplement(clinical_pharmacology)",
        ),
        (
            "idx_cde_review_supplement_compliance",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_compliance ON cde_review_supplement(compliance)",
        ),
        (
            "idx_cde_review_supplement_created_at",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_created_at ON cde_review_supplement(created_at)",
        ),
        (
            "idx_cde_review_supplement_updated_at",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_supplement_updated_at ON cde_review_supplement(updated_at)",
        ),
    ]
    for index_name, index_sql in supplement_indexes:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.warning(
                "  索引 %s 创建失败（若存在重复受理号需先清洗数据）: %s",
                index_name,
                e,
            )
    # endregion


def create_cde_review_direct_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建直接审批公示表：受理号、药品名称、药品类型、承办日期、公示类型。

    受理号建唯一索引；其余列建普通索引。启动时会删除旧的 ``idx_cde_review_direct_acceptance_number``、
    ``uq_cde_review_direct_natural``（若存在）后按新策略重建。
    """
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_review_direct (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        acceptance_number TEXT,  -- 受理号
        drug_name TEXT,  -- 药品名称
        drug_type TEXT,  -- 药品类型
        acceptance_date TEXT,  -- 承办日期
        publicity_type TEXT,  -- 公示类型
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP  -- 更新时间
    )
    """
    if db.table_exists("cde_review_direct"):
        logger.info("  表 cde_review_direct 已存在")
    else:
        logger.info("  表 cde_review_direct 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_review_direct", if_not_exists=True)
        logger.info("  表 cde_review_direct %s", "创建成功" if table_created else "已存在，跳过创建")

    # region 受理号唯一；其余列普通索引（与旧索引互斥时先 DROP）
    if db.table_exists("cde_review_direct"):
        for legacy_index in (
            "idx_cde_review_direct_acceptance_number",
            "uq_cde_review_direct_natural",
        ):
            try:
                db.execute_and_commit(f"DROP INDEX IF EXISTS {legacy_index}")
                logger.info("  已删除旧索引 %s（若存在）", legacy_index)
            except Exception as e:  # noqa: BLE001
                logger.debug("  删除旧索引 %s 跳过: %s", legacy_index, e)

    direct_indexes = [
        (
            "uq_cde_review_direct_acceptance_number",
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cde_review_direct_acceptance_number "
            "ON cde_review_direct(acceptance_number)",
        ),
        (
            "idx_cde_review_direct_publicity_type",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_direct_publicity_type "
            "ON cde_review_direct(publicity_type)",
        ),
        (
            "idx_cde_review_direct_drug_name",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_direct_drug_name ON cde_review_direct(drug_name)",
        ),
        (
            "idx_cde_review_direct_drug_type",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_direct_drug_type ON cde_review_direct(drug_type)",
        ),
        (
            "idx_cde_review_direct_acceptance_date",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_direct_acceptance_date "
            "ON cde_review_direct(acceptance_date)",
        ),
        (
            "idx_cde_review_direct_is_sync",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_direct_is_sync ON cde_review_direct(is_sync)",
        ),
        (
            "idx_cde_review_direct_created_at",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_direct_created_at ON cde_review_direct(created_at)",
        ),
        (
            "idx_cde_review_direct_updated_at",
            "CREATE INDEX IF NOT EXISTS idx_cde_review_direct_updated_at ON cde_review_direct(updated_at)",
        ),
    ]
    for index_name, index_sql in direct_indexes:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.warning(
                "  索引 %s 创建失败（若存在重复受理号需先清洗数据）: %s",
                index_name,
                e,
            )
    # endregion


def create_cde_communication_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建沟通交流表：申请编号、申请单位、会议类型、收到时间、当前状态。

    物理表名为 ``cde_communication``（与附条件公示表 ``cde_consultation`` 区分）。
    申请编号建唯一索引；其余列建普通索引。启动时会删除旧的 ``idx_cde_communication_application_number``（若存在，
    与唯一索引重复）并重建 ``uq_cde_communication_application_number`` 及列索引。
    """
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_communication (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        application_number TEXT,  -- 申请编号
        applicant_unit TEXT,  -- 申请单位
        meeting_type TEXT,  -- 会议类型
        received_time TEXT,  -- 收到时间
        current_status TEXT,  -- 当前状态
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP  -- 更新时间
    )
    """
    if db.table_exists("cde_communication"):
        logger.info("  表 cde_communication 已存在")
    else:
        logger.info("  表 cde_communication 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_communication", if_not_exists=True)
        logger.info("  表 cde_communication %s", "创建成功" if table_created else "已存在，跳过创建")

    # region 申请编号唯一；其余列普通索引
    if db.table_exists("cde_communication"):
        for legacy_index in ("idx_cde_communication_application_number",):
            try:
                db.execute_and_commit(f"DROP INDEX IF EXISTS {legacy_index}")
                logger.info("  已删除旧索引 %s（若存在）", legacy_index)
            except Exception as e:  # noqa: BLE001
                logger.debug("  删除旧索引 %s 跳过: %s", legacy_index, e)

    communication_indexes = [
        (
            "uq_cde_communication_application_number",
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cde_communication_application_number "
            "ON cde_communication(application_number)",
        ),
        (
            "idx_cde_communication_applicant_unit",
            "CREATE INDEX IF NOT EXISTS idx_cde_communication_applicant_unit "
            "ON cde_communication(applicant_unit)",
        ),
        (
            "idx_cde_communication_meeting_type",
            "CREATE INDEX IF NOT EXISTS idx_cde_communication_meeting_type ON cde_communication(meeting_type)",
        ),
        (
            "idx_cde_communication_received_time",
            "CREATE INDEX IF NOT EXISTS idx_cde_communication_received_time ON cde_communication(received_time)",
        ),
        (
            "idx_cde_communication_current_status",
            "CREATE INDEX IF NOT EXISTS idx_cde_communication_current_status ON cde_communication(current_status)",
        ),
        (
            "idx_cde_communication_is_sync",
            "CREATE INDEX IF NOT EXISTS idx_cde_communication_is_sync ON cde_communication(is_sync)",
        ),
        (
            "idx_cde_communication_created_at",
            "CREATE INDEX IF NOT EXISTS idx_cde_communication_created_at ON cde_communication(created_at)",
        ),
        (
            "idx_cde_communication_updated_at",
            "CREATE INDEX IF NOT EXISTS idx_cde_communication_updated_at ON cde_communication(updated_at)",
        ),
    ]
    for index_name, index_sql in communication_indexes:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.warning(
                "  索引 %s 创建失败（若存在重复申请编号需先清洗数据）: %s",
                index_name,
                e,
            )
    # endregion


def create_cde_priority_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建优先审评表。

    含受理号, 药品名称, 注册申请人, 日期与状态, 剂型规格适应症理由及 CDE 侧编码列.
    ``prid_code`` 唯一索引, 其余业务列及 ``is_sync`` 与审计时间列普通索引.
    """
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_priority (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        acceptance_number TEXT,  -- 受理号
        drug_name TEXT,  -- 药品名称
        registrant TEXT,  -- 注册申请人
        acceptance_date TEXT,  -- 承办日期
        application_date TEXT,  -- 申请日期
        publicity_date TEXT,  -- 公示日期
        status TEXT,  -- 状态
        is_rare_disease TEXT,  -- 是否为罕见病药物
        dosage_form TEXT,  -- 剂型
        specification TEXT,  -- 规格
        indication TEXT,  -- 适应症
        reason TEXT,  -- 优先审评理由
        paid_code TEXT,  -- PAID 编码（CDE 侧）
        prid_code TEXT,  -- PRID 编码（CDE 侧）
        acceptid_code TEXT,  -- 受理侧编码 acceptidCODE（CDE 侧）
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP  -- 更新时间
    )
    """
    if db.table_exists("cde_priority"):
        logger.info("  表 cde_priority 已存在")
    else:
        logger.info("  表 cde_priority 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_priority", if_not_exists=True)
        logger.info("  表 cde_priority %s", "创建成功" if table_created else "已存在，跳过创建")
    try:
        db.execute_and_commit("DROP INDEX IF EXISTS uq_cde_priority_prid_paid")
        logger.debug("  已执行 DROP INDEX IF EXISTS uq_cde_priority_prid_paid")
    except Exception as e:  # noqa: BLE001
        logger.debug("  DROP INDEX uq_cde_priority_prid_paid 跳过: %s", e)

    priority_indexes: list[tuple[str, str]] = [
        (
            "idx_cde_priority_acceptance_number",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_acceptance_number ON cde_priority(acceptance_number)",
        ),
        (
            "idx_cde_priority_drug_name",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_drug_name ON cde_priority(drug_name)",
        ),
        (
            "idx_cde_priority_registrant",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_registrant ON cde_priority(registrant)",
        ),
        (
            "idx_cde_priority_acceptance_date",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_acceptance_date ON cde_priority(acceptance_date)",
        ),
        (
            "idx_cde_priority_application_date",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_application_date ON cde_priority(application_date)",
        ),
        (
            "idx_cde_priority_publicity_date",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_publicity_date ON cde_priority(publicity_date)",
        ),
        (
            "idx_cde_priority_status",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_status ON cde_priority(status)",
        ),
        (
            "idx_cde_priority_is_rare_disease",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_is_rare_disease ON cde_priority(is_rare_disease)",
        ),
        (
            "idx_cde_priority_dosage_form",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_dosage_form ON cde_priority(dosage_form)",
        ),
        (
            "idx_cde_priority_specification",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_specification ON cde_priority(specification)",
        ),
        (
            "idx_cde_priority_indication",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_indication ON cde_priority(indication)",
        ),
        (
            "idx_cde_priority_reason",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_reason ON cde_priority(reason)",
        ),
        (
            "idx_cde_priority_paid_code",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_paid_code ON cde_priority(paid_code)",
        ),
        (
            "idx_cde_priority_acceptid_code",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_acceptid_code ON cde_priority(acceptid_code)",
        ),
        (
            "idx_cde_priority_is_sync",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_is_sync ON cde_priority(is_sync)",
        ),
        (
            "idx_cde_priority_created_at",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_created_at ON cde_priority(created_at)",
        ),
        (
            "idx_cde_priority_updated_at",
            "CREATE INDEX IF NOT EXISTS idx_cde_priority_updated_at ON cde_priority(updated_at)",
        ),
        (
            "uq_cde_priority_prid_code",
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cde_priority_prid_code ON cde_priority(prid_code)",
        ),
    ]
    for index_name, index_sql in priority_indexes:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.warning(
                "  索引 %s 创建失败(若 prid_code 存在重复需先清洗数据): %s",
                index_name,
                e,
            )


def create_cde_breakthrough_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建突破性治疗表。

    含受理号、药品名称、注册申请人、日期、罕见病与适应症理由及 CDE 侧编码列。
    """
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_breakthrough (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        acceptance_number TEXT,  -- 受理号
        drug_name TEXT,  -- 药品名称
        registrant TEXT,  -- 注册申请人
        application_date TEXT,  -- 申请日期
        publicity_date TEXT,  -- 公示日期
        publicity_deadline TEXT,  -- 公示截止日期
        is_rare_disease TEXT,  -- 是否为罕见病药物
        indication TEXT,  -- 适应症
        reason TEXT,  -- 拟纳入理由
        acceptid_code TEXT,  -- 受理侧编码 acceptidCODE（CDE 侧）
        bcaid_code TEXT,  -- BCAID 编码（CDE 侧）
        bcnid_code TEXT,  -- BCNID 编码（CDE 侧）
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP  -- 更新时间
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
            "CREATE INDEX IF NOT EXISTS idx_cde_breakthrough_acceptance_number ON cde_breakthrough(acceptance_number)"
        )
        logger.info("  索引 idx_cde_breakthrough_acceptance_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_breakthrough_acceptance_number 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cde_breakthrough_bcaid_bcnid "
            "ON cde_breakthrough(bcaid_code, bcnid_code)"
        )
        logger.info("  唯一索引 uq_cde_breakthrough_bcaid_bcnid 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  唯一索引 uq_cde_breakthrough_bcaid_bcnid 已存在或创建跳过: %s", e)


def create_cde_consultation_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建附条件批准公示表：受理号、药品名称、申请人名称、适应症、注册分类。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_consultation (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        acceptance_number TEXT,  -- 受理号
        drug_name TEXT,  -- 药品名称
        applicant_name TEXT,  -- 申请人名称
        indication TEXT,  -- 适应症
        registration_class TEXT,  -- 注册分类
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP  -- 更新时间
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
            "CREATE INDEX IF NOT EXISTS idx_cde_consultation_acceptance_number ON cde_consultation(acceptance_number)"
        )
        logger.info("  索引 idx_cde_consultation_acceptance_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_consultation_acceptance_number 已存在或创建跳过: %s", e)


def create_cde_problem_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建共性问题公示表：业务编码、类型、回答内容、问题内容、公示时间及审计字段。

    ``problem_type`` 为业务「类型」；``problem_content`` 为「问题内容」；
    ``id_code`` 为 CDE 侧条目编码，建普通索引便于查询。
    """
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_problem (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        id_code TEXT,  -- 业务/列表编码（CDE 侧）
        problem_type TEXT,  -- 类型
        answer_content TEXT,  -- 回答内容
        problem_content TEXT,  -- 问题内容
        publish_time TEXT,  -- 公示时间
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP  -- 更新时间
    )
    """
    if db.table_exists("cde_problem"):
        logger.info("  表 cde_problem 已存在")
        cols = {row["name"] for row in db.query("PRAGMA table_info(cde_problem)")}
        if "problem_type" not in cols:
            logger.info("  表 cde_problem 缺少 problem_type，将补充列")
            db.execute_and_commit("ALTER TABLE cde_problem ADD COLUMN problem_type TEXT")
    else:
        logger.info("  表 cde_problem 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_problem", if_not_exists=True)
        logger.info("  表 cde_problem %s", "创建成功" if table_created else "已存在，跳过创建")
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_problem_id_code ON cde_problem(id_code)"
        )
        logger.info("  索引 idx_cde_problem_id_code 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_problem_id_code 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_problem_problem_type ON cde_problem(problem_type)"
        )
        logger.info("  索引 idx_cde_problem_problem_type 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_problem_problem_type 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_problem_publish_time ON cde_problem(publish_time)"
        )
        logger.info("  索引 idx_cde_problem_publish_time 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_problem_publish_time 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cde_problem_type_id_code "
            "ON cde_problem(problem_type, id_code)"
        )
        logger.info("  唯一索引 uq_cde_problem_type_id_code 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  唯一索引 uq_cde_problem_type_id_code 已存在或创建跳过: %s", e)


def _migrate_cde_default_schema(db: SQLiteClient, logger: logging.Logger) -> None:
    """旧版 cde_default 去掉 serial_number、third_party_id，并补齐 nid_code（可从 third_party_id 回填）。

    Args:
        db: 数据库客户端。
        logger: 日志记录器。

    Note:
        删列依赖 SQLite 3.35+ 的 ``DROP COLUMN``；失败时记录告警，需人工导出/重建表。
    """
    cols = {row["name"] for row in db.query("PRAGMA table_info(cde_default)")}
    # region 1. 删除依赖旧列的索引
    for index_name in ("idx_cde_default_serial_number", "idx_cde_default_third_party_id"):
        try:
            db.execute_and_commit(f"DROP INDEX IF EXISTS {index_name}")
            logger.info("  已删除旧索引 %s", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  删除旧索引 %s 跳过: %s", index_name, e)
    # endregion
    # region 2. 补齐 nid_code，并从 third_party_id 回填
    if "nid_code" not in cols:
        logger.info("  表 cde_default 缺少 nid_code，将补充列")
        db.execute_and_commit("ALTER TABLE cde_default ADD COLUMN nid_code TEXT")
        cols.add("nid_code")
    if "third_party_id" in cols:
        db.execute_and_commit(
            "UPDATE cde_default SET nid_code = third_party_id "
            "WHERE (nid_code IS NULL OR trim(nid_code) = '') "
            "AND third_party_id IS NOT NULL AND trim(third_party_id) != ''"
        )
    # endregion
    # region 3. 删除废弃列（SQLite ≥3.35）
    for drop_col in ("serial_number", "third_party_id"):
        if drop_col not in cols:
            continue
        try:
            db.execute_and_commit(f"ALTER TABLE cde_default DROP COLUMN {drop_col}")
            logger.info("  表 cde_default 已删除列 %s", drop_col)
            cols.discard(drop_col)
        except sqlite3.OperationalError as e:
            logger.warning(
                "  表 cde_default 无法删除列 %s（需 SQLite ≥3.35 或人工迁移表）: %s",
                drop_col,
                e,
            )
    # endregion


def create_cde_default_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建临床试验默示许可表：受理号、药品名称、申请人名称、适应症、注册分类、nid_code、审计字段。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_default (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        acceptance_number TEXT,  -- 受理号
        drug_name TEXT,  -- 药品名称
        applicant_name TEXT,  -- 申请人名称
        indication TEXT,  -- 适应症
        registration_class TEXT,  -- 注册分类
        nid_code TEXT,  -- NID 编码（CDE 侧）
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP  -- 更新时间
    )
    """
    if db.table_exists("cde_default"):
        logger.info("  表 cde_default 已存在")
        _migrate_cde_default_schema(db, logger)
    else:
        logger.info("  表 cde_default 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_default", if_not_exists=True)
        logger.info("  表 cde_default %s", "创建成功" if table_created else "已存在，跳过创建")
    try:
        db.execute_and_commit(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_cde_default_acceptance_number ON cde_default(acceptance_number)"
        )
        logger.info("  唯一索引 idx_cde_default_acceptance_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  唯一索引 idx_cde_default_acceptance_number 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_default_nid_code ON cde_default(nid_code)"
        )
        logger.info("  索引 idx_cde_default_nid_code 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_default_nid_code 已存在或创建跳过: %s", e)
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
            "CREATE INDEX IF NOT EXISTS idx_cde_default_registration_class ON cde_default(registration_class)"
        )
        logger.info("  索引 idx_cde_default_registration_class 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引 idx_cde_default_registration_class 已存在或创建跳过: %s", e)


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
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        id_code TEXT,  -- 目录记录编码（业务唯一）
        approval_number TEXT,  -- 批准文号
        active_ingredient TEXT,  -- 活性成分（中文）
        active_ingredient_en TEXT,  -- 活性成分（英文）
        drug_name TEXT,  -- 药品通用名称（中文）
        drug_name_en TEXT,  -- 药品通用名称（英文）
        product_name TEXT,  -- 商品名（中文）
        product_name_en TEXT,  -- 商品名（英文）
        dosage_form TEXT,  -- 剂型
        route_of_administration TEXT,  -- 给药途径
        strength TEXT,  -- 规格
        is_reference_listed TEXT,  -- 是否参比制剂目录收载
        atc_code TEXT,  -- ATC 代码
        approval_date TEXT,  -- 批准日期
        marketing_authorization_holder TEXT,  -- 上市许可持有人
        manufacturer TEXT,  -- 生产企业
        marketing_status TEXT,  -- 上市状态
        inclusion_category TEXT,  -- 收录类别
        package_insert TEXT,  -- 说明书链接或路径
        review_report TEXT,  -- 审评报告链接或路径
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        is_downloaded INTEGER NOT NULL DEFAULT 0,  -- 详情 HTML 是否已下载（0/1）
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP  -- 更新时间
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


def create_cde_market_drug_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建上市药品目录相关表：受理标识、编码、创建日期、企业、药品名与类型、注册分类、附件及审计字段。

    业务列与 CDE 接口字段一致：``accept_id``、``acceptid_code``、``createddate``、``companys``、``drgnamecn``、
    ``drugtype``、``registerkind``、``attachment``（附件）。
    """
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_market_drug (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        accept_id TEXT,  -- 受理侧 ID（API accept_id）
        acceptid_code TEXT,  -- 受理侧编码（API acceptidCODE）
        createddate TEXT,  -- 创建日期（API createddate）
        companys TEXT,  -- 企业名称（API companys）
        drgnamecn TEXT,  -- 药品中文名称（API drgnamecn）
        drugtype TEXT,  -- 药品类型（API drugtype）
        registerkind TEXT,  -- 注册分类（API registerkind）
        attachment TEXT,  -- 附件（链接、路径或多条 JSON）
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP  -- 更新时间
    )
    """
    if db.table_exists("cde_market_drug"):
        logger.info("  表 cde_market_drug 已存在")
    else:
        logger.info("  表 cde_market_drug 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_market_drug", if_not_exists=True)
        logger.info("  表 cde_market_drug %s", "创建成功" if table_created else "已存在，跳过创建")
    market_indexes: list[tuple[str, str]] = [
        (
            "idx_cde_market_drug_accept_id",
            "CREATE INDEX IF NOT EXISTS idx_cde_market_drug_accept_id ON cde_market_drug(accept_id)",
        ),
        (
            "idx_cde_market_drug_acceptid_code",
            "CREATE INDEX IF NOT EXISTS idx_cde_market_drug_acceptid_code ON cde_market_drug(acceptid_code)",
        ),
        (
            "idx_cde_market_drug_createddate",
            "CREATE INDEX IF NOT EXISTS idx_cde_market_drug_createddate ON cde_market_drug(createddate)",
        ),
        (
            "idx_cde_market_drug_drgnamecn",
            "CREATE INDEX IF NOT EXISTS idx_cde_market_drug_drgnamecn ON cde_market_drug(drgnamecn)",
        ),
        (
            "idx_cde_market_drug_registerkind",
            "CREATE INDEX IF NOT EXISTS idx_cde_market_drug_registerkind ON cde_market_drug(registerkind)",
        ),
    ]
    for index_name, index_sql in market_indexes:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)
    try:
        db.execute_and_commit(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cde_market_drug_acceptid_code "
            "ON cde_market_drug(acceptid_code)"
        )
        logger.info("  唯一索引 uq_cde_market_drug_acceptid_code 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  唯一索引 uq_cde_market_drug_acceptid_code 已存在或创建跳过: %s", e)


def _ensure_cde_material_registration_indexes(
    db: SQLiteClient, logger: logging.Logger, table: str
) -> None:
    """为 ``cde_material_*`` 登记列表表创建登记号、企业名称、更新日期索引。

    Args:
        db: 数据库客户端。
        logger: 日志记录器。
        table: ``cde_material_api``、``cde_material_certificate`` 或 ``cde_material_package``。
    """
    allowed = frozenset({"cde_material_api", "cde_material_certificate", "cde_material_package"})
    if table not in allowed:
        return
    for col in ("registration_number", "company_name", "update_date"):
        idx = f"idx_{table}_{col}"
        try:
            db.execute_and_commit(f"CREATE INDEX IF NOT EXISTS {idx} ON {table}({col})")
            logger.info("  索引 %s 创建成功", idx)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", idx, e)
    if table in ("cde_material_certificate", "cde_material_package"):
        idx = f"idx_{table}_province"
        try:
            db.execute_and_commit(f"CREATE INDEX IF NOT EXISTS {idx} ON {table}(province)")
            logger.info("  索引 %s 创建成功", idx)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", idx, e)
    if table == "cde_material_api":
        idx = f"idx_{table}_validity_period"
        try:
            db.execute_and_commit(f"CREATE INDEX IF NOT EXISTS {idx} ON {table}(validity_period)")
            logger.info("  索引 %s 创建成功", idx)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", idx, e)


def create_cde_material_api_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建原料药登记列表表：登记号、品种名称、企业、地址、来源、包装与规格、更新日期、
    与制剂共同审评审批结果、有效期、备注及审计字段。
    """
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_material_api (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        registration_number TEXT,  -- 登记号
        variety_name TEXT,  -- 品种名称
        company_name TEXT,  -- 企业名称
        company_address TEXT,  -- 企业地址
        product_source TEXT,  -- 产品来源
        package_spec TEXT,  -- 包装规格
        specification TEXT,  -- 规格
        update_date TEXT,  -- 更新日期
        co_review_with_preparation_result TEXT,  -- 与制剂共同审评审批结果
        validity_period TEXT,  -- 有效期
        remarks TEXT,  -- 备注
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP  -- 更新时间
    )
    """
    if db.table_exists("cde_material_api"):
        logger.info("  表 cde_material_api 已存在")
    else:
        logger.info("  表 cde_material_api 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_material_api", if_not_exists=True)
        logger.info("  表 cde_material_api %s", "创建成功" if table_created else "已存在，跳过创建")
    _ensure_cde_material_registration_indexes(db, logger, "cde_material_api")
    try:
        db.execute_and_commit(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cde_material_api_registration_number "
            "ON cde_material_api(registration_number)"
        )
        logger.info("  唯一索引 uq_cde_material_api_registration_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  唯一索引 uq_cde_material_api_registration_number 已存在或创建跳过: %s", e)


def create_cde_material_certificate_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建药用辅料登记列表表：登记号、品种名称、企业、地址、来源、包装与规格、更新日期、
    与制剂共同审评审批结果、省份、备注及审计字段。
    """
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_material_certificate (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        registration_number TEXT,  -- 登记号
        variety_name TEXT,  -- 品种名称
        company_name TEXT,  -- 企业名称
        company_address TEXT,  -- 企业地址
        product_source TEXT,  -- 产品来源
        package_spec TEXT,  -- 包装规格
        specification TEXT,  -- 规格
        update_date TEXT,  -- 更新日期
        co_review_with_preparation_result TEXT,  -- 与制剂共同审评审批结果
        province TEXT,  -- 省份
        remarks TEXT,  -- 备注
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP  -- 更新时间
    )
    """
    if db.table_exists("cde_material_certificate"):
        logger.info("  表 cde_material_certificate 已存在")
    else:
        logger.info("  表 cde_material_certificate 不存在，将创建")
        table_created = db.initialize_table(
            create_sql, "cde_material_certificate", if_not_exists=True
        )
        logger.info("  表 cde_material_certificate %s", "创建成功" if table_created else "已存在，跳过创建")
    _ensure_cde_material_registration_indexes(db, logger, "cde_material_certificate")
    try:
        db.execute_and_commit(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_cde_material_certificate_registration_number "
            "ON cde_material_certificate(registration_number)"
        )
        logger.info("  唯一索引 uq_cde_material_certificate_registration_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug(
            "  唯一索引 uq_cde_material_certificate_registration_number 已存在或创建跳过: %s",
            e,
        )


def create_cde_material_package_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建药包材登记列表表：登记号、品种名称、企业、地址、来源、包装与规格、更新日期、
    与制剂共同审评审批结果、省份、备注及审计字段。
    """
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_material_package (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        registration_number TEXT,  -- 登记号
        variety_name TEXT,  -- 品种名称
        company_name TEXT,  -- 企业名称
        company_address TEXT,  -- 企业地址
        product_source TEXT,  -- 产品来源
        package_spec TEXT,  -- 包装规格
        specification TEXT,  -- 规格
        update_date TEXT,  -- 更新日期
        co_review_with_preparation_result TEXT,  -- 与制剂共同审评审批结果
        province TEXT,  -- 省份
        remarks TEXT,  -- 备注
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP  -- 更新时间
    )
    """
    if db.table_exists("cde_material_package"):
        logger.info("  表 cde_material_package 已存在")
    else:
        logger.info("  表 cde_material_package 不存在，将创建")
        table_created = db.initialize_table(create_sql, "cde_material_package", if_not_exists=True)
        logger.info("  表 cde_material_package %s", "创建成功" if table_created else "已存在，跳过创建")
    _ensure_cde_material_registration_indexes(db, logger, "cde_material_package")


def create_cde_chemical_drug_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建中国上市化学药品目录表：id_code 唯一、活性成分、批准文号（普通索引）、持有人及同步/下载标记等。"""
    create_sql = """
    CREATE TABLE IF NOT EXISTS cde_chemical_drug (
        id INTEGER PRIMARY KEY AUTOINCREMENT,  -- 自增主键
        id_code TEXT,  -- 目录记录编码（业务唯一）
        approval_number TEXT,  -- 批准文号
        active_ingredient TEXT,  -- 活性成分（中文）
        active_ingredient_en TEXT,  -- 活性成分（英文）
        drug_name TEXT,  -- 药品通用名称（中文）
        drug_name_en TEXT,  -- 药品通用名称（英文）
        product_name TEXT,  -- 商品名（中文）
        product_name_en TEXT,  -- 商品名（英文）
        dosage_form TEXT,  -- 剂型
        route_of_administration TEXT,  -- 给药途径
        strength TEXT,  -- 规格
        is_reference_listed TEXT,  -- 是否参比制剂目录收载
        atc_code TEXT,  -- ATC 代码
        approval_date TEXT,  -- 批准日期
        marketing_authorization_holder TEXT,  -- 上市许可持有人
        manufacturer TEXT,  -- 生产企业
        marketing_status TEXT,  -- 上市状态
        inclusion_category TEXT,  -- 收录类别
        package_insert TEXT,  -- 说明书链接或路径
        review_report TEXT,  -- 审评报告链接或路径
        is_sync INTEGER NOT NULL DEFAULT 0,  -- 是否已同步（0/1）
        is_downloaded INTEGER NOT NULL DEFAULT 0,  -- 详情 HTML 是否已下载（0/1）
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,  -- 创建时间
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP  -- 更新时间
    )
    """
    if db.table_exists("cde_chemical_drug"):
        logger.info("  表 cde_chemical_drug 已存在")
        master_rows = db.query("SELECT sql FROM sqlite_master WHERE type='table' AND name='cde_chemical_drug'")
        table_sql = (master_rows[0]["sql"] if master_rows else "") or ""
        cols = {row["name"] for row in db.query("PRAGMA table_info(cde_chemical_drug)")}
        if _cde_chemical_drug_ddl_has_approval_unique(table_sql):
            _rebuild_cde_chemical_drug_table(db, logger)
            cols = {row["name"] for row in db.query("PRAGMA table_info(cde_chemical_drug)")}
        if "is_sync" not in cols:
            logger.info("  表 cde_chemical_drug 缺少 is_sync，将补充列")
            db.execute_and_commit("ALTER TABLE cde_chemical_drug ADD COLUMN is_sync INTEGER NOT NULL DEFAULT 0")
            cols.add("is_sync")
        if "is_downloaded" not in cols:
            logger.info("  表 cde_chemical_drug 缺少 is_downloaded，将补充列")
            db.execute_and_commit("ALTER TABLE cde_chemical_drug ADD COLUMN is_downloaded INTEGER NOT NULL DEFAULT 0")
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
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_cde_chemical_drug_id_code ON cde_chemical_drug(id_code)"
        )
        logger.info("  唯一索引 idx_cde_chemical_drug_id_code 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  唯一索引 idx_cde_chemical_drug_id_code 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_chemical_drug_approval_number ON cde_chemical_drug(approval_number)"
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
        logger.debug("  索引 idx_cde_chemical_drug_marketing_authorization_holder 已存在或创建跳过: %s", e)
    try:
        db.execute_and_commit(
            "CREATE INDEX IF NOT EXISTS idx_cde_chemical_drug_marketing_status ON cde_chemical_drug(marketing_status)"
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
    create_cde_communication_table,
    create_cde_priority_table,
    create_cde_breakthrough_table,
    create_cde_consultation_table,
    create_cde_problem_table,
    create_cde_default_table,
    create_cde_market_drug_table,
    create_cde_material_api_table,
    create_cde_material_certificate_table,
    create_cde_material_package_table,
    create_cde_chemical_drug_table,
]
