"""研究者数据库初始化与表结构创建.

供 common.worker.run_with_database 使用的表创建函数在此定义.

表说明:
  - trials_investigator_names: 研究者名称汇总表.
  - trials_standard_investigators: 标准研究者表.
"""

import logging

from common.database import SQLiteClient


def create_trials_investigator_names_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 trials_investigator_names 表(如果不存在)."""
    table_name = "trials_investigator_names"

    if db.table_exists(table_name):
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS trials_investigator_names (
        id INTEGER PRIMARY KEY AUTOINCREMENT,        -- 主键ID
        name TEXT NOT NULL,                           -- 研究者姓名
        clean_name TEXT,                              -- 清洗后姓名
        institution_name TEXT,                        -- 机构名称
        institution_clean_name TEXT,                  -- 清洗后机构名称
        degree TEXT,                                  -- 学位
        title TEXT,                                   -- 职称
        phone TEXT,                                   -- 电话
        email TEXT,                                   -- 邮箱
        specialty_name TEXT,                          -- 专业名称
        category TEXT,                                -- 分类
        source TEXT,                                  -- 来源
        third_party_id TEXT,                          -- 第三方ID
        country TEXT,                                 -- 国家
        province TEXT,                                -- 省
        city TEXT,                                    -- 市
        district TEXT,                                -- 区
        address TEXT,                                 -- 详细地址
        is_manual INTEGER NOT NULL DEFAULT 0,         -- 是否手动录入
        is_sync INTEGER NOT NULL DEFAULT 0,           -- 是否已同步
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 创建时间
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 更新时间
        UNIQUE (name, institution_name, source, third_party_id)
    )
    """
    created = db.initialize_table(create_table_sql, table_name, if_not_exists=True)
    logger.info("  表 %s%s", table_name, " 创建成功" if created else " 已存在，跳过创建")

    # 索引
    indexes = [
        (
            "idx_tin_name",
            "CREATE INDEX IF NOT EXISTS idx_tin_name ON trials_investigator_names(name)",
        ),
        (
            "idx_tin_clean_name",
            "CREATE INDEX IF NOT EXISTS idx_tin_clean_name ON trials_investigator_names(clean_name)",
        ),
        (
            "idx_tin_institution_name",
            "CREATE INDEX IF NOT EXISTS idx_tin_institution_name ON trials_investigator_names(institution_name)",
        ),
        (
            "idx_tin_institution_clean_name",
            "CREATE INDEX IF NOT EXISTS idx_tin_institution_clean_name "
            "ON trials_investigator_names(institution_clean_name)",
        ),
        (
            "idx_tin_is_manual",
            "CREATE INDEX IF NOT EXISTS idx_tin_is_manual ON trials_investigator_names(is_manual)",
        ),
        (
            "idx_tin_is_sync",
            "CREATE INDEX IF NOT EXISTS idx_tin_is_sync ON trials_investigator_names(is_sync)",
        ),
        (
            "uq_tin_name_institution_source_third_party_id",
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_tin_name_institution_source_third_party_id "
            "ON trials_investigator_names(name, institution_name, source, third_party_id)",
        ),
    ]
    for index_name, index_sql in indexes:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_trials_standard_investigators_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 trials_standard_investigators 表(如果不存在)."""
    table_name = "trials_standard_investigators"

    if db.table_exists(table_name):
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS trials_standard_investigators (
        id INTEGER PRIMARY KEY AUTOINCREMENT,        -- 主键ID
        name TEXT NOT NULL,                           -- 研究者姓名
        clean_name TEXT,                              -- 清洗后姓名
        institution_name TEXT,                        -- 机构名称
        institution_clean_name TEXT,                  -- 清洗后机构名称
        degree TEXT,                                  -- 学位
        title TEXT,                                   -- 职称
        phone TEXT,                                   -- 电话
        email TEXT,                                   -- 邮箱
        specialty_name TEXT,                          -- 专业名称
        aliases TEXT,                                 -- 别名列表
        country TEXT,                                 -- 国家
        province TEXT,                                -- 省
        city TEXT,                                    -- 市
        district TEXT,                                -- 区
        address TEXT,                                 -- 详细地址
        is_manual INTEGER NOT NULL DEFAULT 0,         -- 是否手动录入
        is_sync INTEGER NOT NULL DEFAULT 0,           -- 是否已同步
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 创建时间
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, -- 更新时间
        UNIQUE (name, institution_name)
    )
    """
    created = db.initialize_table(create_table_sql, table_name, if_not_exists=True)
    logger.info("  表 %s%s", table_name, " 创建成功" if created else " 已存在，跳过创建")

    indexes = [
        (
            "idx_tsi_name",
            "CREATE INDEX IF NOT EXISTS idx_tsi_name ON trials_standard_investigators(name)",
        ),
        (
            "idx_tsi_inv_clean_name",
            "CREATE INDEX IF NOT EXISTS idx_tsi_inv_clean_name ON trials_standard_investigators(clean_name)",
        ),
        (
            "idx_tsi_institution_name",
            "CREATE INDEX IF NOT EXISTS idx_tsi_institution_name ON trials_standard_investigators(institution_name)",
        ),
        (
            "idx_tsi_institution_clean_name",
            "CREATE INDEX IF NOT EXISTS idx_tsi_institution_clean_name "
            "ON trials_standard_investigators(institution_clean_name)",
        ),
        (
            "idx_tsi_is_manual",
            "CREATE INDEX IF NOT EXISTS idx_tsi_is_manual ON trials_standard_investigators(is_manual)",
        ),
        (
            "idx_tsi_is_sync",
            "CREATE INDEX IF NOT EXISTS idx_tsi_is_sync ON trials_standard_investigators(is_sync)",
        ),
        (
            "uq_tsi_name_institution_name",
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_tsi_name_institution_name "
            "ON trials_standard_investigators(name, institution_name)",
        ),
    ]
    for index_name, index_sql in indexes:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


table_creators = [
    create_trials_investigator_names_table,
    create_trials_standard_investigators_table,
]
