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
        id INTEGER PRIMARY KEY AUTOINCREMENT,        -- 主键ID
        registration_number TEXT NOT NULL,            -- 注册号
        research_title TEXT,                          -- 研究标题
        institution TEXT,                              -- 研究机构
        trial_id TEXT,                                -- 试验ID
        research_type TEXT,                           -- 研究类型
        registration_time DATE,                       -- 注册时间
        history_url TEXT,                             -- 历史URL
        is_download INTEGER DEFAULT 0,                -- 是否已下载
        is_sync INTEGER NOT NULL DEFAULT 0,           -- 是否已同步
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 创建时间
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 更新时间
        is_update INTEGER NOT NULL DEFAULT 0,          -- 是否已更新
        delete_status INTEGER NOT NULL DEFAULT 0       -- 删除状态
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
                "CREATE INDEX IF NOT EXISTS idx_ctr_trials_registration_number ON ctr_trials(registration_number)",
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
        id INTEGER PRIMARY KEY AUTOINCREMENT,                          -- 主键ID
        registration_number TEXT NOT NULL,                              -- 注册号
        last_refreshed_date TEXT,                                       -- 最后刷新日期
        registration_date TEXT,                                         -- 注册日期
        registration_status TEXT,                                       -- 注册状态(中文)
        registration_status_en TEXT,                                    -- 注册状态(英文)
        public_title TEXT,                                              -- 公开标题(中文)
        public_title_en TEXT,                                           -- 公开标题(英文)
        english_acronym TEXT,                                           -- 英文缩写(中文)
        english_acronym_en TEXT,                                        -- 英文缩写(英文)
        scientific_title TEXT,                                          -- 科学标题(中文)
        scientific_title_en TEXT,                                       -- 科学标题(英文)
        study_subject_id TEXT,                                          -- 研究受试者ID
        applicant TEXT,                                                 -- 申请人(中文)
        applicant_en TEXT,                                              -- 申请人(英文)
        study_leader TEXT,                                              -- 研究负责人(中文)
        study_leader_en TEXT,                                           -- 研究负责人(英文)
        applicant_phone TEXT,                                           -- 申请人电话
        study_leader_phone TEXT,                                        -- 研究负责人电话
        applicant_fax TEXT,                                             -- 申请人传真
        study_leader_fax TEXT,                                          -- 研究负责人传真
        applicant_email TEXT,                                           -- 申请人邮箱
        study_leader_email TEXT,                                        -- 研究负责人邮箱
        applicant_website TEXT,                                         -- 申请人网站
        study_leader_website TEXT,                                      -- 研究负责人网站
        applicant_address TEXT,                                         -- 申请人地址(中文)
        applicant_address_en TEXT,                                      -- 申请人地址(英文)
        study_leader_address TEXT,                                      -- 研究负责人地址(中文)
        study_leader_address_en TEXT,                                   -- 研究负责人地址(英文)
        applicant_postcode TEXT,                                        -- 申请人邮编
        study_leader_postcode TEXT,                                     -- 研究负责人邮编
        applicant_institution TEXT,                                     -- 申请人单位(中文)
        applicant_institution_en TEXT,                                  -- 申请人单位(英文)
        leader_affiliation TEXT,                                        -- 负责人所属单位(中文)
        leader_affiliation_en TEXT,                                     -- 负责人所属单位(英文)
        ethic_committee_approved TEXT,                                  -- 伦理委员会批准(中文)
        ethic_committee_approved_en TEXT,                               -- 伦理委员会批准(英文)
        ethic_committee_no TEXT,                                        -- 伦理委员会批件号
        ethic_committee_file TEXT,                                      -- 伦理委员会批件文件
        ethic_committee_name TEXT,                                      -- 伦理委员会名称(中文)
        ethic_committee_name_en TEXT,                                   -- 伦理委员会名称(英文)
        ethic_committee_approval_date TEXT,                             -- 伦理委员会批准日期
        ethic_committee_contact_name TEXT,                              -- 伦理委员会联系人(中文)
        ethic_committee_contact_name_en TEXT,                           -- 伦理委员会联系人(英文)
        ethic_committee_contact_address TEXT,                           -- 伦理委员会联系地址(中文)
        ethic_committee_contact_address_en TEXT,                        -- 伦理委员会联系地址(英文)
        ethic_committee_contact_phone TEXT,                             -- 伦理委员会联系电话
        ethic_committee_contact_email TEXT,                             -- 伦理委员会联系邮箱
        primary_sponsor TEXT,                                           -- 主要申办方(中文)
        primary_sponsor_en TEXT,                                        -- 主要申办方(英文)
        primary_sponsor_address TEXT,                                   -- 主要申办方地址(中文)
        primary_sponsor_address_en TEXT,                                -- 主要申办方地址(英文)
        secondary_sponsor TEXT,                                         -- 副申办方
        funding_source TEXT,                                            -- 资金来源(中文)
        funding_source_en TEXT,                                         -- 资金来源(英文)
        target_disease TEXT,                                            -- 目标疾病(中文)
        target_disease_en TEXT,                                         -- 目标疾病(英文)
        target_disease_code TEXT,                                       -- 目标疾病代码(中文)
        target_disease_code_en TEXT,                                    -- 目标疾病代码(英文)
        study_type TEXT,                                                -- 研究类型(中文)
        study_type_en TEXT,                                             -- 研究类型(英文)
        study_phase TEXT,                                               -- 研究分期(中文)
        study_phase_en TEXT,                                            -- 研究分期(英文)
        study_design TEXT,                                              -- 研究设计(中文)
        study_design_en TEXT,                                           -- 研究设计(英文)
        study_objectives TEXT,                                          -- 研究目标(中文)
        study_objectives_en TEXT,                                       -- 研究目标(英文)
        treatment_description TEXT,                                     -- 治疗说明(中文)
        treatment_description_en TEXT,                                  -- 治疗说明(英文)
        inclusion_criteria TEXT,                                        -- 纳入标准(中文)
        inclusion_criteria_en TEXT,                                     -- 纳入标准(英文)
        exclusion_criteria TEXT,                                        -- 排除标准(中文)
        exclusion_criteria_en TEXT,                                     -- 排除标准(英文)
        study_execution_start_time TEXT,                                -- 研究执行开始时间
        study_execution_end_time TEXT,                                  -- 研究执行结束时间
        recruiting_start_time TEXT,                                     -- 招募开始时间
        recruiting_end_time TEXT,                                       -- 招募结束时间
        interventions TEXT,                                             -- 干预措施
        recruitment_locations TEXT,                                     -- 招募地点
        outcomes TEXT,                                                  -- 结局指标
        sample_collection TEXT,                                         -- 样本采集
        recruiting_status TEXT,                                         -- 招募状态(中文)
        recruiting_status_en TEXT,                                      -- 招募状态(英文)
        participant_age TEXT,                                           -- 参与者年龄
        gender TEXT,                                                    -- 性别
        randomization_method TEXT,                                      -- 随机化方法(中文)
        randomization_method_en TEXT,                                   -- 随机化方法(英文)
        result_publication TEXT,                                        -- 结果发表
        blinding TEXT,                                                  -- 盲法(中文)
        blinding_en TEXT,                                               -- 盲法(英文)
        final_results TEXT,                                             -- 最终结果(中文)
        final_results_en TEXT,                                          -- 最终结果(英文)
        ipd_sharing TEXT,                                               -- IPD共享(中文)
        ipd_sharing_method TEXT,                                        -- IPD共享方式(中文)
        ipd_sharing_method_en TEXT,                                     -- IPD共享方式(英文)
        data_management TEXT,                                           -- 数据管理(中文)
        data_management_en TEXT,                                        -- 数据管理(英文)
        safety_committee TEXT,                                          -- 安全委员会(中文)
        safety_committee_en TEXT,                                       -- 安全委员会(英文)
        is_sync INTEGER NOT NULL DEFAULT 0,                             -- 是否已同步
        is_parsed INTEGER DEFAULT 0,                                    -- 是否已解析
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,                 -- 创建时间
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,                 -- 更新时间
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
            "CREATE INDEX IF NOT EXISTS idx_ctr_trials_details_is_parsed ON ctr_trials_details(is_parsed)",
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
        id INTEGER PRIMARY KEY AUTOINCREMENT,        -- 主键ID
        registration_number TEXT NOT NULL,            -- 注册号
        institution_name TEXT NOT NULL,               -- 机构名称
        organization_level TEXT,                      -- 机构级别
        country TEXT,                                 -- 国家
        province TEXT,                                -- 省
        city TEXT,                                    -- 市
        district TEXT,                                -- 区
        address TEXT,                                 -- 详细地址
        is_lead_unit INTEGER NOT NULL DEFAULT 0,      -- 是否牵头单位
        is_sync INTEGER NOT NULL DEFAULT 0,           -- 是否已同步
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 创建时间
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 更新时间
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
        id INTEGER PRIMARY KEY AUTOINCREMENT,        -- 主键ID
        registration_number TEXT NOT NULL,            -- 注册号
        institution_name TEXT,                        -- 机构名称
        investigator_name TEXT,                       -- 研究者姓名
        phone TEXT,                                   -- 电话
        fax TEXT,                                     -- 传真
        email TEXT,                                   -- 邮箱
        country TEXT,                                 -- 国家
        province TEXT,                                -- 省
        city TEXT,                                    -- 市
        district TEXT,                                -- 区
        address TEXT,                                 -- 详细地址
        is_sync INTEGER NOT NULL DEFAULT 0,           -- 是否已同步
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 创建时间
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 更新时间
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
        id INTEGER PRIMARY KEY AUTOINCREMENT,                          -- 主键ID
        registration_number TEXT NOT NULL,                              -- 注册号
        last_refreshed_date TEXT,                                       -- 最后刷新日期
        registration_date TEXT,                                         -- 注册日期
        registration_status TEXT,                                       -- 注册状态(中文)
        registration_status_en TEXT,                                    -- 注册状态(英文)
        public_title TEXT,                                              -- 公开标题(中文)
        public_title_en TEXT,                                           -- 公开标题(英文)
        english_acronym TEXT,                                           -- 英文缩写(中文)
        english_acronym_en TEXT,                                        -- 英文缩写(英文)
        scientific_title TEXT,                                          -- 科学标题(中文)
        scientific_title_en TEXT,                                       -- 科学标题(英文)
        study_subject_id TEXT,                                          -- 研究受试者ID
        applicant TEXT,                                                 -- 申请人(中文)
        applicant_en TEXT,                                              -- 申请人(英文)
        study_leader TEXT,                                              -- 研究负责人(中文)
        study_leader_en TEXT,                                           -- 研究负责人(英文)
        applicant_phone TEXT,                                           -- 申请人电话
        study_leader_phone TEXT,                                        -- 研究负责人电话
        applicant_fax TEXT,                                             -- 申请人传真
        study_leader_fax TEXT,                                          -- 研究负责人传真
        applicant_email TEXT,                                           -- 申请人邮箱
        study_leader_email TEXT,                                        -- 研究负责人邮箱
        applicant_website TEXT,                                         -- 申请人网站
        study_leader_website TEXT,                                      -- 研究负责人网站
        applicant_address TEXT,                                         -- 申请人地址(中文)
        applicant_address_en TEXT,                                      -- 申请人地址(英文)
        study_leader_address TEXT,                                      -- 研究负责人地址(中文)
        study_leader_address_en TEXT,                                   -- 研究负责人地址(英文)
        applicant_postcode TEXT,                                        -- 申请人邮编
        study_leader_postcode TEXT,                                     -- 研究负责人邮编
        applicant_institution TEXT,                                     -- 申请人单位(中文)
        applicant_institution_en TEXT,                                  -- 申请人单位(英文)
        leader_affiliation TEXT,                                        -- 负责人所属单位(中文)
        leader_affiliation_en TEXT,                                     -- 负责人所属单位(英文)
        ethic_committee_approved TEXT,                                  -- 伦理委员会批准(中文)
        ethic_committee_approved_en TEXT,                               -- 伦理委员会批准(英文)
        ethic_committee_no TEXT,                                        -- 伦理委员会批件号
        ethic_committee_file TEXT,                                      -- 伦理委员会批件文件
        ethic_committee_name TEXT,                                      -- 伦理委员会名称(中文)
        ethic_committee_name_en TEXT,                                   -- 伦理委员会名称(英文)
        ethic_committee_approval_date TEXT,                             -- 伦理委员会批准日期
        ethic_committee_contact_name TEXT,                              -- 伦理委员会联系人(中文)
        ethic_committee_contact_name_en TEXT,                           -- 伦理委员会联系人(英文)
        ethic_committee_contact_address TEXT,                           -- 伦理委员会联系地址(中文)
        ethic_committee_contact_address_en TEXT,                        -- 伦理委员会联系地址(英文)
        ethic_committee_contact_phone TEXT,                             -- 伦理委员会联系电话
        ethic_committee_contact_email TEXT,                             -- 伦理委员会联系邮箱
        primary_sponsor TEXT,                                           -- 主要申办方(中文)
        primary_sponsor_en TEXT,                                        -- 主要申办方(英文)
        primary_sponsor_address TEXT,                                   -- 主要申办方地址(中文)
        primary_sponsor_address_en TEXT,                                -- 主要申办方地址(英文)
        secondary_sponsor TEXT,                                         -- 副申办方
        funding_source TEXT,                                            -- 资金来源(中文)
        funding_source_en TEXT,                                         -- 资金来源(英文)
        target_disease TEXT,                                            -- 目标疾病(中文)
        target_disease_en TEXT,                                         -- 目标疾病(英文)
        target_disease_code TEXT,                                       -- 目标疾病代码(中文)
        target_disease_code_en TEXT,                                    -- 目标疾病代码(英文)
        study_type TEXT,                                                -- 研究类型(中文)
        study_type_en TEXT,                                             -- 研究类型(英文)
        study_phase TEXT,                                               -- 研究分期(中文)
        study_phase_en TEXT,                                            -- 研究分期(英文)
        study_design TEXT,                                              -- 研究设计(中文)
        study_design_en TEXT,                                           -- 研究设计(英文)
        study_objectives TEXT,                                          -- 研究目标(中文)
        study_objectives_en TEXT,                                       -- 研究目标(英文)
        treatment_description TEXT,                                     -- 治疗说明(中文)
        treatment_description_en TEXT,                                  -- 治疗说明(英文)
        inclusion_criteria TEXT,                                        -- 纳入标准(中文)
        inclusion_criteria_en TEXT,                                     -- 纳入标准(英文)
        exclusion_criteria TEXT,                                        -- 排除标准(中文)
        exclusion_criteria_en TEXT,                                     -- 排除标准(英文)
        study_execution_start_time TEXT,                                -- 研究执行开始时间
        study_execution_end_time TEXT,                                  -- 研究执行结束时间
        recruiting_start_time TEXT,                                     -- 招募开始时间
        recruiting_end_time TEXT,                                       -- 招募结束时间
        interventions TEXT,                                             -- 干预措施
        recruitment_locations TEXT,                                     -- 招募地点
        outcomes TEXT,                                                  -- 结局指标
        sample_collection TEXT,                                         -- 样本采集
        recruiting_status TEXT,                                         -- 招募状态(中文)
        recruiting_status_en TEXT,                                      -- 招募状态(英文)
        participant_age TEXT,                                           -- 参与者年龄
        gender TEXT,                                                    -- 性别
        randomization_method TEXT,                                      -- 随机化方法(中文)
        randomization_method_en TEXT,                                   -- 随机化方法(英文)
        result_publication TEXT,                                        -- 结果发表
        blinding TEXT,                                                  -- 盲法(中文)
        blinding_en TEXT,                                               -- 盲法(英文)
        final_results TEXT,                                             -- 最终结果(中文)
        final_results_en TEXT,                                          -- 最终结果(英文)
        ipd_sharing TEXT,                                               -- IPD共享(中文)
        ipd_sharing_method TEXT,                                        -- IPD共享方式(中文)
        ipd_sharing_method_en TEXT,                                     -- IPD共享方式(英文)
        data_management TEXT,                                           -- 数据管理(中文)
        data_management_en TEXT,                                        -- 数据管理(英文)
        safety_committee TEXT,                                          -- 安全委员会(中文)
        safety_committee_en TEXT,                                       -- 安全委员会(英文)
        is_sync INTEGER NOT NULL DEFAULT 0,                             -- 是否已同步
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,                 -- 创建时间
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP                  -- 更新时间
    )
    """
    table_created = db.initialize_table(create_table_sql, table_name, if_not_exists=True)
    if table_created:
        logger.info("  表 %s 创建成功", table_name)
    table_exists_after = db.table_exists(table_name)
    if table_exists_after:
        try:
            db.execute_and_commit('DROP INDEX IF EXISTS "idx_ctr_trials_change_details_reg_no_refresh"')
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
        id INTEGER PRIMARY KEY AUTOINCREMENT,        -- 主键ID
        registration_number TEXT NOT NULL,            -- 注册号
        version_time TEXT,                            -- 版本时间
        is_download INTEGER NOT NULL DEFAULT 0,       -- 是否已下载
        file_url TEXT,                                -- 文件URL
        diff_data TEXT,                               -- 差异数据
        is_sync INTEGER NOT NULL DEFAULT 0,           -- 是否已同步
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 创建时间
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP  -- 更新时间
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
