"""CDE 数据库基础：重试、初始化及建表。

注意：本模块不使用外键约束，所有表之间通过业务逻辑维护数据一致性。
"""

import logging

from common.database import SQLiteClient


def create_cde_trials_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cde_trials 数据表（如果不存在）

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cde_trials"

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cde_trials (
        id INTEGER PRIMARY KEY AUTOINCREMENT, -- 自增主键
        registration_number TEXT UNIQUE NOT NULL, -- 登记号（试验注册号）
        first_public_info_date TEXT, -- 首次公示信息日期
        related_registration_number TEXT, -- 相关登记号
        drug_name TEXT, -- 药物名称
        former_name TEXT, -- 曾用名
        drug_type TEXT, -- 药物类型
        acceptance_number TEXT, -- 受理号/备案号
        indication TEXT, -- 适应症
        professional_title TEXT, -- 试验专业题目
        popular_title TEXT, -- 试验通俗题目
        trial_protocol_number TEXT, -- 试验方案编号
        latest_protocol_version TEXT, -- 方案最新版本号
        version_date TEXT, -- 版本日期
        combined_medication TEXT, -- 是否联合用药
        applicant_name TEXT, -- 申请人名称
        contact_name TEXT, -- 联系人姓名
        contact_landline TEXT, -- 联系人座机
        contact_mobile TEXT, -- 联系人手机
        contact_email TEXT, -- 联系人邮箱
        contact_address TEXT, -- 联系人地址
        contact_zip_code TEXT, -- 联系人邮编
        trial_purpose TEXT, -- 试验目的
        trial_classification TEXT, -- 试验分类
        trial_phase TEXT, -- 试验分期
        design_type TEXT, -- 设计类型
        randomization TEXT, -- 随机化
        blinding TEXT, -- 盲法
        trial_scope TEXT, -- 试验范围
        age TEXT, -- 年龄要求
        gender TEXT, -- 性别要求
        healthy_volunteers TEXT, -- 健康受试者
        inclusion_criteria TEXT, -- 入选标准
        exclusion_criteria TEXT, -- 排除标准
        test_drug TEXT, -- 试验药
        control_drug TEXT, -- 对照药
        primary_endpoints TEXT, -- 主要终点指标
        secondary_endpoints TEXT, -- 次要终点指标
        data_monitoring_committee TEXT, -- 数据监察委员会
        insurance_for_subjects TEXT, -- 受试者保险
        principal_investigator_info TEXT, -- 主要研究者信息
        participating_institutions_info TEXT, -- 参加机构信息
        ethics_committee_info TEXT, -- 伦理委员会信息
        trial_status TEXT, -- 试验状态
        trial_status_desc TEXT, -- 试验状态说明
        target_enrollment_domestic INTEGER, -- 目标入组人数（国内）
        target_enrollment_foreign INTEGER, -- 目标入组人数（国外）
        current_enrollment_domestic INTEGER, -- 当前入组人数（国内）
        current_enrollment_foreign INTEGER, -- 当前入组人数（国外）
        total_actual_enrollment_domestic INTEGER, -- 实际入组总人数（国内）
        total_actual_enrollment_foreign INTEGER, -- 实际入组总人数（国外）
        target_enrollment TEXT, -- 目标入组（文本汇总）
        current_enrollment TEXT, -- 当前入组（文本汇总）
        total_actual_enrollment TEXT, -- 实际入组（文本汇总）
        first_consent_date_domestic TEXT, -- 首例知情同意日期（国内）
        first_consent_date_foreign TEXT, -- 首例知情同意日期（国外）
        first_enrollment_date_domestic TEXT, -- 首例入组日期（国内）
        first_enrollment_date_foreign TEXT, -- 首例入组日期（国外）
        completion_date_domestic TEXT, -- 完成日期（国内）
        completion_date_foreign TEXT, -- 完成日期（国外）
        clinical_trial_results_summary TEXT, -- 临床试验结果摘要
        is_parsed INTEGER DEFAULT 0, -- 是否已解析（0/1）
        delete_status INTEGER DEFAULT 0, -- 删除标记（0 正常）
        is_sync INTEGER NOT NULL DEFAULT 0, -- 是否已同步（0/1）
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 创建时间
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP -- 更新时间
    )
    """
    db.execute_and_commit(create_table_sql)
    logger.info("  表 %s 初始化完成", table_name)

    # 创建索引
    for index_sql, index_name in [
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_is_parsed ON cde_trials(is_parsed)",
            "idx_cde_trials_is_parsed",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_delete_status ON cde_trials(delete_status)",
            "idx_cde_trials_delete_status",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_registration_number ON cde_trials(registration_number)",
            "idx_cde_trials_registration_number",
        ),
    ]:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_cde_trials_change_logs_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cde_trials_change_logs 数据表（如果不存在）

    用于存储试验数据变更记录。表内不含 source_file_path、compare_file_path 列。
    若库中已存在旧表且含该两列，可通过 MCP 或手动执行（SQLite 3.35+）：
    ALTER TABLE cde_trials_change_logs DROP COLUMN source_file_path;
    ALTER TABLE cde_trials_change_logs DROP COLUMN compare_file_path;

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cde_trials_change_logs"

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cde_trials_change_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, -- 自增主键
        registration_number TEXT NOT NULL, -- 登记号
        source_date TEXT NOT NULL, -- 源快照日期（较旧侧，对应比对基准日）
        compare_date TEXT NOT NULL, -- 对比快照日期（较新侧）
        related_registration_number_old TEXT, -- 相关登记号（旧值）
        related_registration_number_new TEXT, -- 相关登记号（新值）
        former_name_old TEXT, -- 曾用名（旧值）
        former_name_new TEXT, -- 曾用名（新值）
        popular_title_old TEXT, -- 通俗题目（旧值）
        popular_title_new TEXT, -- 通俗题目（新值）
        trial_protocol_dup_reason_old TEXT, -- 试验方案重复原因（旧值）
        trial_protocol_dup_reason_new TEXT, -- 试验方案重复原因（新值）
        latest_protocol_version_old TEXT, -- 方案最新版本号（旧值）
        latest_protocol_version_new TEXT, -- 方案最新版本号（新值）
        version_date_old TEXT, -- 版本日期（旧值）
        version_date_new TEXT, -- 版本日期（新值）
        contact_name_old TEXT, -- 联系人姓名（旧值）
        contact_name_new TEXT, -- 联系人姓名（新值）
        contact_landline_old TEXT, -- 联系人座机（旧值）
        contact_landline_new TEXT, -- 联系人座机（新值）
        contact_mobile_old TEXT, -- 联系人手机（旧值）
        contact_mobile_new TEXT, -- 联系人手机（新值）
        contact_email_old TEXT, -- 联系人邮箱（旧值）
        contact_email_new TEXT, -- 联系人邮箱（新值）
        contact_address_old TEXT, -- 联系人地址（旧值）
        contact_address_new TEXT, -- 联系人地址（新值）
        contact_zip_code_old TEXT, -- 联系人邮编（旧值）
        contact_zip_code_new TEXT, -- 联系人邮编（新值）
        funding_source_old TEXT, -- 经费来源（旧值）
        funding_source_new TEXT, -- 经费来源（新值）
        inclusion_criteria_old TEXT, -- 入选标准（旧值）
        inclusion_criteria_new TEXT, -- 入选标准（新值）
        exclusion_criteria_old TEXT, -- 排除标准（旧值）
        exclusion_criteria_new TEXT, -- 排除标准（新值）
        insurance_for_subjects_old TEXT, -- 受试者保险（旧值）
        insurance_for_subjects_new TEXT, -- 受试者保险（新值）
        principal_investigator_info_old TEXT, -- 主要研究者信息（旧值）
        principal_investigator_info_new TEXT, -- 主要研究者信息（新值）
        participating_institutions_info_old TEXT, -- 参加机构信息（旧值）
        participating_institutions_info_new TEXT, -- 参加机构信息（新值）
        trial_status_old TEXT, -- 试验状态（旧值）
        trial_status_new TEXT, -- 试验状态（新值）
        current_enrollment_domestic_old INTEGER, -- 当前入组人数国内（旧值）
        current_enrollment_domestic_new INTEGER, -- 当前入组人数国内（新值）
        current_enrollment_foreign_old INTEGER, -- 当前入组人数国外（旧值）
        current_enrollment_foreign_new INTEGER, -- 当前入组人数国外（新值）
        is_sync INTEGER NOT NULL DEFAULT 0, -- 是否已同步（0/1）
        created_at TEXT DEFAULT (datetime('now','localtime')) -- 创建时间（本地）
    )
    """
    db.execute_and_commit(create_table_sql)
    logger.info("  表 %s 初始化完成", table_name)

    # 创建唯一索引（如果不存在），用于 ON CONFLICT 操作
    create_unique_index_sql = """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_cde_trials_change_logs_unique
    ON cde_trials_change_logs (registration_number, source_date, compare_date)
    """
    try:
        db.execute(create_unique_index_sql)
        db.commit()
    except Exception as e:
        # 如果索引已存在或其他错误，记录但不中断
        logger.debug("  创建唯一索引时出现异常（可能已存在）: %s", e)


def create_cde_trials_institutions_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cde_trials_institutions 数据表（如果不存在）

    用于存储参与机构的明细数据。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cde_trials_institutions"

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cde_trials_institutions (
        id INTEGER PRIMARY KEY AUTOINCREMENT, -- 自增主键
        registration_number TEXT NOT NULL, -- 登记号
        institution_name TEXT, -- 机构名称
        country_or_region TEXT, -- 国家或地区
        province TEXT, -- 省（州）
        city TEXT, -- 市
        postal_address TEXT, -- 通讯地址
        is_lead_unit INTEGER DEFAULT 0, -- 是否组长单位（0/1）
        is_sync INTEGER NOT NULL DEFAULT 0, -- 是否已同步（0/1）
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 创建时间
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 更新时间
        UNIQUE(registration_number, institution_name) -- 登记号+机构名唯一
    )
    """
    db.execute_and_commit(create_table_sql)
    logger.info("  表 %s 初始化完成", table_name)

    # 创建索引
    for index_sql, index_name in [
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_institutions_registration_number "
            "ON cde_trials_institutions(registration_number)",
            "idx_cde_trials_institutions_registration_number",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_institutions_institution_name "
            "ON cde_trials_institutions(institution_name)",
            "idx_cde_trials_institutions_institution_name",
        ),
    ]:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_cde_trials_investigators_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cde_trials_investigators 数据表（如果不存在）

    用于存储研究者的明细数据。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cde_trials_investigators"

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cde_trials_investigators (
        id INTEGER PRIMARY KEY AUTOINCREMENT, -- 自增主键
        registration_number TEXT NOT NULL, -- 登记号
        institution_name TEXT NOT NULL, -- 所属机构名称
        name TEXT, -- 研究者姓名
        degree TEXT, -- 学位
        professional_title TEXT, -- 职称
        phone TEXT, -- 电话
        email TEXT, -- 邮箱
        postal_address TEXT, -- 通讯地址
        postal_code TEXT, -- 邮编
        country_or_region TEXT, -- 国家或地区
        province TEXT, -- 省（州）
        city TEXT, -- 市
        is_principal_investigator INTEGER NOT NULL DEFAULT 0, -- 是否主要研究者（0/1）
        is_sync INTEGER NOT NULL DEFAULT 0, -- 是否已同步（0/1）
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 创建时间
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 更新时间
        UNIQUE(registration_number, institution_name, name) -- 登记号+机构+姓名唯一
    )
    """
    db.execute_and_commit(create_table_sql)
    logger.info("  表 %s 初始化完成", table_name)

    # 创建索引
    for index_sql, index_name in [
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_investigators_registration_number "
            "ON cde_trials_investigators(registration_number)",
            "idx_cde_trials_investigators_registration_number",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_investigators_institution_name "
            "ON cde_trials_investigators(institution_name)",
            "idx_cde_trials_investigators_institution_name",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_investigators_name ON cde_trials_investigators(name)",
            "idx_cde_trials_investigators_name",
        ),
    ]:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_cde_trials_sponsors_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cde_trials_sponsors 数据表（如果不存在）

    用于存储申办方的明细数据。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cde_trials_sponsors"

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cde_trials_sponsors (
        id INTEGER PRIMARY KEY AUTOINCREMENT, -- 自增主键
        registration_number TEXT NOT NULL, -- 登记号
        institution_name TEXT NOT NULL, -- 申办方/机构名称
        contact_name TEXT, -- 联系人姓名
        contact_landline TEXT, -- 联系人座机
        contact_mobile TEXT, -- 联系人手机
        contact_email TEXT, -- 联系人邮箱
        contact_postal_address TEXT, -- 联系人通讯地址
        contact_postal_code TEXT, -- 联系人邮编
        is_sync INTEGER NOT NULL DEFAULT 0, -- 是否已同步（0/1）
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 创建时间
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 更新时间
        UNIQUE(registration_number, institution_name) -- 登记号+机构名唯一
    )
    """
    db.execute_and_commit(create_table_sql)
    logger.info("  表 %s 初始化完成", table_name)

    # 创建索引
    for index_sql, index_name in [
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_sponsors_registration_number "
            "ON cde_trials_sponsors(registration_number)",
            "idx_cde_trials_sponsors_registration_number",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_sponsors_institution_name "
            "ON cde_trials_sponsors(institution_name)",
            "idx_cde_trials_sponsors_institution_name",
        ),
    ]:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_cde_trials_drug_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cde_trials_drug 数据表（如果不存在）

    用于存储试验药物明细（与 cde_trials 主表一对多）。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cde_trials_drug"

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cde_trials_drug (
        id INTEGER PRIMARY KEY AUTOINCREMENT, -- 自增主键
        registration_number TEXT NOT NULL, -- 登记号
        drug_name TEXT, -- 药物名称
        drug_type TEXT, -- 药物类型
        indication TEXT, -- 适应症
        generic_name_cn TEXT, -- 中文通用名
        generic_name_en TEXT, -- 英文通用名
        product_name TEXT, -- 商品名称
        dosage_form TEXT, -- 剂型
        specification TEXT, -- 规格
        dosage_usage TEXT, -- 用法用量
        treatment_duration TEXT, -- 用药时程
        is_sync INTEGER NOT NULL DEFAULT 0, -- 是否已同步（0/1）
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 创建时间
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 更新时间
        UNIQUE(registration_number, drug_name, generic_name_cn, product_name, dosage_form, specification) -- 业务唯一（同登记号下同药维度）
    )
    """
    db.execute_and_commit(create_table_sql)
    logger.info("  表 %s 初始化完成", table_name)

    for index_sql, index_name in [
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_drug_registration_number "
            "ON cde_trials_drug(registration_number)",
            "idx_cde_trials_drug_registration_number",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_drug_drug_name ON cde_trials_drug(drug_name)",
            "idx_cde_trials_drug_drug_name",
        ),
    ]:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_cde_trials_ethics_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cde_trials_ethics 数据表（如果不存在）

    用于存储伦理委员会审查信息明细（与 cde_trials 主表一对多）。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cde_trials_ethics"

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cde_trials_ethics (
        id INTEGER PRIMARY KEY AUTOINCREMENT, -- 自增主键
        registration_number TEXT NOT NULL, -- 登记号
        name TEXT, -- 伦理委员会名称
        review_conclusion TEXT, -- 审查结论
        approval_date TEXT, -- 批准日期
        is_sync INTEGER NOT NULL DEFAULT 0, -- 是否已同步（0/1）
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 创建时间
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 更新时间
        UNIQUE(registration_number, name) -- 登记号+伦理委员会名称唯一
    )
    """
    db.execute_and_commit(create_table_sql)
    logger.info("  表 %s 初始化完成", table_name)

    for index_sql, index_name in [
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_ethics_registration_number "
            "ON cde_trials_ethics(registration_number)",
            "idx_cde_trials_ethics_registration_number",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_ethics_name ON cde_trials_ethics(name)",
            "idx_cde_trials_ethics_name",
        ),
    ]:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_cde_trials_statistics_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 cde_trials_statistics 数据表（如果不存在）

    用于存储每个试验的统计指标计算结果（入组率、时间效率、设计特征、复杂度等）。

    Args:
        db: SQLite 客户端对象
        logger: 日志对象
    """
    table_name = "cde_trials_statistics"

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS cde_trials_statistics (
        id INTEGER PRIMARY KEY AUTOINCREMENT, -- 自增主键
        registration_number TEXT UNIQUE NOT NULL, -- 登记号
        enrollment_completion_rate_domestic REAL, -- 入组完成率（国内）%
        enrollment_completion_rate_foreign REAL, -- 入组完成率（国外）%
        enrollment_completion_rate_overall REAL, -- 入组完成率（整体）%
        domestic_contribution_rate REAL, -- 国内贡献率 %
        enrollment_speed_domestic REAL, -- 入组速度（国内）人/天
        enrollment_speed_foreign REAL, -- 入组速度（国外）人/天
        avg_enrollment_per_center_domestic REAL, -- 每中心平均入组数（国内）
        avg_enrollment_per_center_foreign REAL, -- 每中心平均入组数（国外）
        trial_total_duration_days INTEGER, -- 试验总时长（天）
        startup_time_days INTEGER, -- 启动时间（天）
        recruitment_period_days INTEGER, -- 招募期（天）
        followup_period_days INTEGER, -- 随访期（天）
        trial_phase TEXT, -- 试验分期
        design_type TEXT, -- 设计类型
        randomization TEXT, -- 随机化
        blinding TEXT, -- 盲法
        trial_scope TEXT, -- 试验范围
        has_dmc INTEGER DEFAULT 0, -- 是否设DMC（0/1）
        has_insurance INTEGER DEFAULT 0, -- 是否购买保险（0/1）
        primary_endpoint_count INTEGER, -- 主要终点个数
        secondary_endpoint_count INTEGER, -- 次要终点个数
        inclusion_criteria_count INTEGER, -- 入选标准条目数
        exclusion_criteria_count INTEGER, -- 排除标准条目数
        criteria_total_count INTEGER, -- 标准总数
        gender_requirement TEXT, -- 性别要求
        age_requirement TEXT, -- 年龄要求
        allows_healthy_volunteers INTEGER DEFAULT 0, -- 允许健康受试者（0/1）
        participating_center_count INTEGER, -- 参与中心总数
        domestic_center_count INTEGER, -- 国内中心数
        foreign_center_count INTEGER, -- 国外中心数
        pi_count INTEGER, -- 主要研究者人数
        drug_type TEXT, -- 药物类型
        test_drug_count INTEGER, -- 试验药品种数
        control_drug_count INTEGER, -- 对照药品种数
        is_combined_medication INTEGER DEFAULT 0, -- 是否联合用药（0/1）
        trial_status TEXT, -- 试验状态
        has_results_summary INTEGER DEFAULT 0, -- 是否有结果摘要（0/1）
        is_terminated_early INTEGER DEFAULT 0, -- 是否提前终止（0/1）
        enrollment_efficiency_index REAL, -- 入组效率指数
        domestic_contribution_index REAL, -- 国内贡献指数
        complexity_index REAL, -- 复杂性指数
        calc_version TEXT DEFAULT '1.0', -- 计算规则版本
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 创建时间
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP -- 更新时间
    )
    """
    db.execute_and_commit(create_table_sql)
    logger.info("  表 %s 初始化完成", table_name)

    for index_sql, index_name in [
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_statistics_trial_phase "
            "ON cde_trials_statistics(trial_phase)",
            "idx_cde_trials_statistics_trial_phase",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_statistics_trial_status "
            "ON cde_trials_statistics(trial_status)",
            "idx_cde_trials_statistics_trial_status",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_cde_trials_statistics_drug_type "
            "ON cde_trials_statistics(drug_type)",
            "idx_cde_trials_statistics_drug_type",
        ),
    ]:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


# ---------------------------------------------------------------------------
# 表创建器列表：供 main.py 或其他入口统一调用初始化所有表
# ---------------------------------------------------------------------------
table_creators = [
    create_cde_trials_table,
    create_cde_trials_change_logs_table,
    create_cde_trials_institutions_table,
    create_cde_trials_investigators_table,
    create_cde_trials_sponsors_table,
    create_cde_trials_drug_table,
    create_cde_trials_ethics_table,
    create_cde_trials_statistics_table,
]
