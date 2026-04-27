"""ChiCTR 数据库初始化与表结构创建.

供 common.worker.run_with_database 使用的表创建函数在此定义.
"""

import logging

from common.database import SQLiteClient


def create_ctr_trials_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 ctr_trials 表(如果不存在). 供 run_with_database 调用."""
    table_name = "ctr_trials"

    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS ctr_trials (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        registration_number TEXT NOT NULL,
        research_title TEXT,
        institution TEXT,
        trial_id TEXT,
        research_type TEXT,
        registration_time DATE,
        history_url TEXT,
        is_download INTEGER DEFAULT 0,
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        is_update INTEGER NOT NULL DEFAULT 0,
        delete_status INTEGER NOT NULL DEFAULT 0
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

    # 创建唯一索引和普通索引
    if table_exists_after:
        unique_idx_sql = (
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_ctr_trials_registration_number_unique "
            "ON ctr_trials(registration_number)"
        )
        try:
            db.execute_and_commit(unique_idx_sql)
            logger.info("  唯一索引 idx_ctr_trials_registration_number_unique 创建成功")
        except Exception as e:  # noqa: BLE001
            logger.debug("  唯一索引已存在或创建跳过: %s", e)
        for index_name, index_sql in [
            (
                "idx_ctr_trials_registration_number",
                "CREATE INDEX IF NOT EXISTS idx_ctr_trials_registration_number "
                "ON ctr_trials(registration_number)",
            ),
            (
                "idx_ctr_trials_is_download",
                "CREATE INDEX IF NOT EXISTS idx_ctr_trials_is_download ON ctr_trials(is_download)",
            ),
            (
                "idx_ctr_trials_delete_status",
                "CREATE INDEX IF NOT EXISTS idx_ctr_trials_delete_status ON ctr_trials(delete_status)",
            ),
        ]:
            try:
                db.execute_and_commit(index_sql)
                logger.info("  索引 %s 创建成功", index_name)
            except Exception as e:  # noqa: BLE001
                logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_ctr_trials_details_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 ctr_trials_details 表(如果不存在). 供 run_with_database 调用."""
    table_name = "ctr_trials_details"

    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS ctr_trials_details (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        registration_number TEXT NOT NULL,
        last_refreshed_date TEXT,
        registration_date TEXT,
        registration_status TEXT,
        registration_status_en TEXT,
        public_title TEXT,
        public_title_en TEXT,
        english_acronym TEXT,
        english_acronym_en TEXT,
        scientific_title TEXT,
        scientific_title_en TEXT,
        study_subject_id TEXT,
        applicant TEXT,
        applicant_en TEXT,
        study_leader TEXT,
        study_leader_en TEXT,
        applicant_phone TEXT,
        study_leader_phone TEXT,
        applicant_fax TEXT,
        study_leader_fax TEXT,
        applicant_email TEXT,
        study_leader_email TEXT,
        applicant_website TEXT,
        study_leader_website TEXT,
        applicant_address TEXT,
        applicant_address_en TEXT,
        study_leader_address TEXT,
        study_leader_address_en TEXT,
        applicant_postcode TEXT,
        study_leader_postcode TEXT,
        applicant_institution TEXT,
        applicant_institution_en TEXT,
        leader_affiliation TEXT,
        leader_affiliation_en TEXT,
        ethic_committee_approved TEXT,
        ethic_committee_approved_en TEXT,
        ethic_committee_no TEXT,
        ethic_committee_file TEXT,
        ethic_committee_name TEXT,
        ethic_committee_name_en TEXT,
        ethic_committee_approval_date TEXT,
        ethic_committee_contact_name TEXT,
        ethic_committee_contact_name_en TEXT,
        ethic_committee_contact_address TEXT,
        ethic_committee_contact_address_en TEXT,
        ethic_committee_contact_phone TEXT,
        ethic_committee_contact_email TEXT,
        primary_sponsor TEXT,
        primary_sponsor_en TEXT,
        primary_sponsor_address TEXT,
        primary_sponsor_address_en TEXT,
        secondary_sponsor TEXT,
        funding_source TEXT,
        funding_source_en TEXT,
        target_disease TEXT,
        target_disease_en TEXT,
        target_disease_code TEXT,
        target_disease_code_en TEXT,
        study_type TEXT,
        study_type_en TEXT,
        study_phase TEXT,
        study_phase_en TEXT,
        study_design TEXT,
        study_design_en TEXT,
        study_objectives TEXT,
        study_objectives_en TEXT,
        treatment_description TEXT,
        treatment_description_en TEXT,
        inclusion_criteria TEXT,
        inclusion_criteria_en TEXT,
        exclusion_criteria TEXT,
        exclusion_criteria_en TEXT,
        study_execution_start_time TEXT,
        study_execution_end_time TEXT,
        recruiting_start_time TEXT,
        recruiting_end_time TEXT,
        interventions TEXT,
        recruitment_locations TEXT,
        outcomes TEXT,
        sample_collection TEXT,
        recruiting_status TEXT,
        recruiting_status_en TEXT,
        participant_age TEXT,
        gender TEXT,
        randomization_method TEXT,
        randomization_method_en TEXT,
        result_publication TEXT,
        blinding TEXT,
        blinding_en TEXT,
        final_results TEXT,
        final_results_en TEXT,
        ipd_sharing TEXT,
        ipd_sharing_method TEXT,
        ipd_sharing_method_en TEXT,
        data_management TEXT,
        data_management_en TEXT,
        safety_committee TEXT,
        safety_committee_en TEXT,
        is_sync INTEGER NOT NULL DEFAULT 0,
        is_parsed INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(registration_number)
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

    # 唯一约束：registration_number 不可重复，供 INSERT ... ON CONFLICT(registration_number) DO NOTHING 使用
    if table_exists_after:
        unique_idx_sql = (
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_ctr_trials_details_registration_number_unique "
            "ON ctr_trials_details(registration_number)"
        )
        try:
            db.execute_and_commit(unique_idx_sql)
            logger.info("  唯一索引 idx_ctr_trials_details_registration_number_unique 创建成功")
        except Exception as e:  # noqa: BLE001
            logger.debug("  唯一索引已存在或创建跳过: %s", e)

    # 创建索引，便于按 registration_number、日期、is_parsed 查询
    for index_name, index_sql in [
        (
            "idx_ctr_trials_details_registration_number",
            "CREATE INDEX IF NOT EXISTS idx_ctr_trials_details_registration_number "
            "ON ctr_trials_details(registration_number)",
        ),
        (
            "idx_ctr_trials_details_last_refreshed_date",
            "CREATE INDEX IF NOT EXISTS idx_ctr_trials_details_last_refreshed_date "
            "ON ctr_trials_details(last_refreshed_date)",
        ),
        (
            "idx_ctr_trials_details_registration_date",
            "CREATE INDEX IF NOT EXISTS idx_ctr_trials_details_registration_date "
            "ON ctr_trials_details(registration_date)",
        ),
        (
            "idx_ctr_trials_details_is_parsed",
            "CREATE INDEX IF NOT EXISTS idx_ctr_trials_details_is_parsed "
            "ON ctr_trials_details(is_parsed)",
        ),
    ]:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_ctr_trials_institutions_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 ctr_trials_institutions 表(如果不存在). 供 run_with_database 调用."""
    table_name = "ctr_trials_institutions"

    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS ctr_trials_institutions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        registration_number TEXT NOT NULL,
        institution_name TEXT NOT NULL,
        organization_level TEXT,
        country TEXT,
        province TEXT,
        city TEXT,
        district TEXT,
        address TEXT,
        is_lead_unit INTEGER NOT NULL DEFAULT 0,
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE (registration_number, institution_name)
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

    # 创建索引
    for index_name, index_sql in [
        (
            "idx_ctr_trials_institutions_registration_number",
            "CREATE INDEX IF NOT EXISTS idx_ctr_trials_institutions_registration_number "
            "ON ctr_trials_institutions(registration_number)",
        ),
        (
            "idx_ctr_trials_institutions_institution_name",
            "CREATE INDEX IF NOT EXISTS idx_ctr_trials_institutions_institution_name "
            "ON ctr_trials_institutions(institution_name)",
        ),
    ]:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)

    # 创建唯一索引: (registration_number, institution_name), 确保同一试验下机构不重复.
    unique_index_sql = """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_ctr_trials_institutions_unique
    ON ctr_trials_institutions (registration_number, institution_name)
    """
    unique_index_name = "idx_ctr_trials_institutions_unique"
    try:
        db.execute_and_commit(unique_index_sql)
        logger.info("  唯一索引 %s 创建成功", unique_index_name)
    except Exception as e:  # noqa: BLE001
        logger.debug("  唯一索引 %s 已存在或创建跳过: %s", unique_index_name, e)


def create_ctr_trials_investigators_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 ctr_trials_investigators 表(如果不存在). 供 run_with_database 调用."""
    table_name = "ctr_trials_investigators"

    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS ctr_trials_investigators (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        registration_number TEXT NOT NULL,
        institution_name TEXT,
        investigator_name TEXT,
        phone TEXT,
        fax TEXT,
        email TEXT,
        country TEXT,
        province TEXT,
        city TEXT,
        district TEXT,
        address TEXT,
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE (registration_number, institution_name, investigator_name)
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

    # 创建唯一索引: (registration_number, institution_name, investigator_name), 确保同一试验下机构+研究者唯一.
    unique_index_sql = """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_ctr_trials_investigators_unique
    ON ctr_trials_investigators (registration_number, institution_name, investigator_name)
    """
    unique_index_name = "idx_ctr_trials_investigators_unique"
    try:
        db.execute_and_commit(unique_index_sql)
        logger.info("  唯一索引 %s 创建成功", unique_index_name)
    except Exception as e:  # noqa: BLE001
        logger.debug("  唯一索引 %s 已存在或创建跳过: %s", unique_index_name, e)

    # 创建普通索引
    for index_name, index_sql in [
        (
            "idx_ctr_trials_investigators_registration_number",
            "CREATE INDEX IF NOT EXISTS idx_ctr_trials_investigators_registration_number "
            "ON ctr_trials_investigators(registration_number)",
        ),
        (
            "idx_ctr_trials_investigators_institution_name",
            "CREATE INDEX IF NOT EXISTS idx_ctr_trials_investigators_institution_name "
            "ON ctr_trials_investigators(institution_name)",
        ),
    ]:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_ctr_trials_change_details_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 ctr_trials_change_details 表(如果不存在). 表结构与 ctr_trials_details 一致但无 is_parsed.

    建表后为 (registration_number, last_refreshed_date) 创建唯一复合索引，与 insert 的 ON CONFLICT 一致。
    若库中曾存在错误单列唯一约束等历史结构，需自行处理后再跑初始化。
    """
    table_name = "ctr_trials_change_details"
    if db.table_exists(table_name):
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS ctr_trials_change_details (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        registration_number TEXT NOT NULL,
        last_refreshed_date TEXT,
        registration_date TEXT,
        registration_status TEXT,
        registration_status_en TEXT,
        public_title TEXT,
        public_title_en TEXT,
        english_acronym TEXT,
        english_acronym_en TEXT,
        scientific_title TEXT,
        scientific_title_en TEXT,
        study_subject_id TEXT,
        applicant TEXT,
        applicant_en TEXT,
        study_leader TEXT,
        study_leader_en TEXT,
        applicant_phone TEXT,
        study_leader_phone TEXT,
        applicant_fax TEXT,
        study_leader_fax TEXT,
        applicant_email TEXT,
        study_leader_email TEXT,
        applicant_website TEXT,
        study_leader_website TEXT,
        applicant_address TEXT,
        applicant_address_en TEXT,
        study_leader_address TEXT,
        study_leader_address_en TEXT,
        applicant_postcode TEXT,
        study_leader_postcode TEXT,
        applicant_institution TEXT,
        applicant_institution_en TEXT,
        leader_affiliation TEXT,
        leader_affiliation_en TEXT,
        ethic_committee_approved TEXT,
        ethic_committee_approved_en TEXT,
        ethic_committee_no TEXT,
        ethic_committee_file TEXT,
        ethic_committee_name TEXT,
        ethic_committee_name_en TEXT,
        ethic_committee_approval_date TEXT,
        ethic_committee_contact_name TEXT,
        ethic_committee_contact_name_en TEXT,
        ethic_committee_contact_address TEXT,
        ethic_committee_contact_address_en TEXT,
        ethic_committee_contact_phone TEXT,
        ethic_committee_contact_email TEXT,
        primary_sponsor TEXT,
        primary_sponsor_en TEXT,
        primary_sponsor_address TEXT,
        primary_sponsor_address_en TEXT,
        secondary_sponsor TEXT,
        funding_source TEXT,
        funding_source_en TEXT,
        target_disease TEXT,
        target_disease_en TEXT,
        target_disease_code TEXT,
        target_disease_code_en TEXT,
        study_type TEXT,
        study_type_en TEXT,
        study_phase TEXT,
        study_phase_en TEXT,
        study_design TEXT,
        study_design_en TEXT,
        study_objectives TEXT,
        study_objectives_en TEXT,
        treatment_description TEXT,
        treatment_description_en TEXT,
        inclusion_criteria TEXT,
        inclusion_criteria_en TEXT,
        exclusion_criteria TEXT,
        exclusion_criteria_en TEXT,
        study_execution_start_time TEXT,
        study_execution_end_time TEXT,
        recruiting_start_time TEXT,
        recruiting_end_time TEXT,
        interventions TEXT,
        recruitment_locations TEXT,
        outcomes TEXT,
        sample_collection TEXT,
        recruiting_status TEXT,
        recruiting_status_en TEXT,
        participant_age TEXT,
        gender TEXT,
        randomization_method TEXT,
        randomization_method_en TEXT,
        result_publication TEXT,
        blinding TEXT,
        blinding_en TEXT,
        final_results TEXT,
        final_results_en TEXT,
        ipd_sharing TEXT,
        ipd_sharing_method TEXT,
        ipd_sharing_method_en TEXT,
        data_management TEXT,
        data_management_en TEXT,
        safety_committee TEXT,
        safety_committee_en TEXT,
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """
    table_created = db.initialize_table(create_table_sql, table_name, if_not_exists=True)
    if table_created:
        logger.info("  表 %s 创建成功", table_name)
    table_exists_after = db.table_exists(table_name)
    if table_exists_after:
        try:
            db.execute_and_commit(
                'DROP INDEX IF EXISTS "idx_ctr_trials_change_details_reg_no_refresh"'
            )
        except Exception as e:  # noqa: BLE001
            logger.debug("  删除旧复合索引: %s", e)
        unique_pair_sql = (
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_ctr_trials_change_details_reg_no_refresh "
            "ON ctr_trials_change_details(registration_number, last_refreshed_date)"
        )
        try:
            db.execute_and_commit(unique_pair_sql)
            logger.info(
                "  唯一复合索引 idx_ctr_trials_change_details_reg_no_refresh "
                "(registration_number, last_refreshed_date) 创建成功",
            )
        except Exception as e:  # noqa: BLE001
            logger.warning(
                "  唯一复合索引 idx_ctr_trials_change_details_reg_no_refresh 创建失败 "
                "（可能存在 (registration_number, last_refreshed_date) 重复数据）: %s",
                e,
            )
        for index_name, index_sql in [
            (
                "idx_ctr_trials_change_details_registration_number",
                "CREATE INDEX IF NOT EXISTS idx_ctr_trials_change_details_registration_number "
                "ON ctr_trials_change_details(registration_number)",
            ),
            (
                "idx_ctr_trials_change_details_last_refreshed_date",
                "CREATE INDEX IF NOT EXISTS idx_ctr_trials_change_details_last_refreshed_date "
                "ON ctr_trials_change_details(last_refreshed_date)",
            ),
            (
                "idx_ctr_trials_change_details_registration_date",
                "CREATE INDEX IF NOT EXISTS idx_ctr_trials_change_details_registration_date "
                "ON ctr_trials_change_details(registration_date)",
            ),
        ]:
            try:
                db.execute_and_commit(index_sql)
                logger.info("  索引 %s 创建成功", index_name)
            except Exception as e:  # noqa: BLE001
                logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)
    else:
        logger.error("  表 %s 验证失败，表不存在", table_name)


def create_ctr_trials_changes_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 ctr_trials_changes 表(如果不存在). 供 run_with_database 调用."""
    table_name = "ctr_trials_changes"

    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS ctr_trials_changes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        registration_number TEXT NOT NULL,
        version_time TEXT,
        is_download INTEGER NOT NULL DEFAULT 0,
        file_url TEXT,
        diff_data TEXT,
        is_sync INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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

    unique_index_sql = """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_ctr_trials_changes_unique
    ON ctr_trials_changes (registration_number, version_time)
    """
    try:
        db.execute_and_commit(unique_index_sql)
        logger.info("  唯一索引 idx_ctr_trials_changes_unique 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  唯一索引已存在或创建跳过: %s", e)

    # 创建普通索引
    index_sql = """
    CREATE INDEX IF NOT EXISTS idx_ctr_trials_changes_registration_number
    ON ctr_trials_changes(registration_number)
    """
    try:
        db.execute_and_commit(index_sql)
        logger.info("  索引 idx_ctr_trials_changes_registration_number 创建成功")
    except Exception as e:  # noqa: BLE001
        logger.debug("  索引已存在或创建跳过: %s", e)


table_creators = [
    create_ctr_trials_table,
    create_ctr_trials_details_table,
    create_ctr_trials_institutions_table,
    create_ctr_trials_investigators_table,
    create_ctr_trials_change_details_table,
    create_ctr_trials_changes_table,
]
