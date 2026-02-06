"""机构数据库初始化与表结构创建.

供 common.worker.run_with_database 使用的表创建函数在此定义.
"""

import logging

from common.database import SQLiteClient


def create_trials_areas_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 trials_areas 表(如果不存在). 供 run_with_database 调用."""
    table_name = "trials_areas"

    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS trials_areas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        country TEXT NOT NULL,
        province TEXT,
        city TEXT,
        district TEXT,
        code TEXT,
        level INTEGER NOT NULL DEFAULT 1,
        parent_id INTEGER,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        full_name TEXT,
        UNIQUE (country, province, city, district)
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


def create_trials_institution_names_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 trials_institution_names 表(如果不存在). 供 run_with_database 调用."""
    table_name = "trials_institution_names"

    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS trials_institution_names (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        clean_name TEXT,
        category TEXT,
        country TEXT,
        province TEXT,
        city TEXT,
        district TEXT,
        address TEXT,
        source TEXT,
        third_party_id TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE (name, third_party_id, source)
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

    # 创建唯一索引: (name, third_party_id, source), 确保同一名称、第三方ID和来源的组合不重复.
    unique_index_sql = """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_trials_institution_names_unique
    ON trials_institution_names (name, third_party_id, source)
    """
    unique_index_name = "idx_trials_institution_names_unique"
    try:
        db.execute_and_commit(unique_index_sql)
        logger.info("  唯一索引 %s 创建成功", unique_index_name)
    except Exception as e:  # noqa: BLE001
        logger.debug("  唯一索引 %s 已存在或创建跳过: %s", unique_index_name, e)


table_creators = [
    create_trials_areas_table,
    create_trials_institution_names_table,
]
