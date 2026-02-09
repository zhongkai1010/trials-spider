"""机构数据库初始化与表结构创建.

供 common.worker.run_with_database 使用的表创建函数在此定义.

按 category 拆分为 4 张独立表（不含 category 字段）：
  - trials_institution_cn_pure_names
  - trials_institution_cn_eng_mixed_names
  - trials_institution_eng_pure_names
  - trials_institution_none_lang_names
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


def _create_institution_category_table(
    db: SQLiteClient, logger: logging.Logger, table_name: str
) -> None:
    """通用：创建按 category 拆分的机构名称表（不含 category 字段）。"""
    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        clean_name TEXT,
        country TEXT,
        province TEXT,
        city TEXT,
        district TEXT,
        address TEXT,
        source TEXT,
        third_party_id TEXT,
        is_manual INTEGER NOT NULL DEFAULT 0,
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

    # 创建唯一索引: (name, third_party_id, source)
    index_name = f"idx_{table_name}_unique"
    unique_index_sql = f"""
    CREATE UNIQUE INDEX IF NOT EXISTS {index_name}
    ON {table_name} (name, third_party_id, source)
    """
    try:
        db.execute_and_commit(unique_index_sql)
        logger.info("  唯一索引 %s 创建成功", index_name)
    except Exception as e:  # noqa: BLE001
        logger.debug("  唯一索引 %s 已存在或创建跳过: %s", index_name, e)


def create_trials_institution_cn_pure_names_table(
    db: SQLiteClient, logger: logging.Logger
) -> None:
    """创建 trials_institution_cn_pure_names 表(如果不存在)."""
    _create_institution_category_table(db, logger, "trials_institution_cn_pure_names")


def create_trials_institution_cn_eng_mixed_names_table(
    db: SQLiteClient, logger: logging.Logger
) -> None:
    """创建 trials_institution_cn_eng_mixed_names 表(如果不存在)."""
    _create_institution_category_table(db, logger, "trials_institution_cn_eng_mixed_names")


def create_trials_institution_eng_pure_names_table(
    db: SQLiteClient, logger: logging.Logger
) -> None:
    """创建 trials_institution_eng_pure_names 表(如果不存在)."""
    _create_institution_category_table(db, logger, "trials_institution_eng_pure_names")


def create_trials_institution_none_lang_names_table(
    db: SQLiteClient, logger: logging.Logger
) -> None:
    """创建 trials_institution_none_lang_names 表(如果不存在)."""
    _create_institution_category_table(db, logger, "trials_institution_none_lang_names")


table_creators = [
    create_trials_areas_table,
    create_trials_institution_cn_pure_names_table,
    create_trials_institution_cn_eng_mixed_names_table,
    create_trials_institution_eng_pure_names_table,
    create_trials_institution_none_lang_names_table,
]
