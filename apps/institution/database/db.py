"""机构数据库初始化与表结构创建.

供 common.worker.run_with_database 使用的表创建函数在此定义.

表说明：
  - trials_areas: 地区表
  - trials_institution_names: 机构名称汇总表（含 category 字段，1_cde/2_ctr/3_cfdi 写入）
  - trials_benchmark_institutions: 基准机构表（中英文名、别名、地区、地址）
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
        country_code TEXT,
        province TEXT,
        city TEXT,
        district TEXT,
        code TEXT,
        short_name TEXT,
        full_name TEXT,
        level INTEGER NOT NULL DEFAULT 1,
        parent_id INTEGER,
        population TEXT,
        area TEXT,
        area_code TEXT,
        postal_code TEXT,
        overview TEXT,
        introduction TEXT,
        summary TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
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

    # 创建索引
    if table_exists_after:
        for index_name, index_sql in [
            (
                "idx_trials_areas_country",
                "CREATE INDEX IF NOT EXISTS idx_trials_areas_country ON trials_areas(country)",
            ),
            (
                "idx_trials_areas_province",
                "CREATE INDEX IF NOT EXISTS idx_trials_areas_province ON trials_areas(province)",
            ),
            (
                "idx_trials_areas_parent_id",
                "CREATE INDEX IF NOT EXISTS idx_trials_areas_parent_id ON trials_areas(parent_id)",
            ),
            (
                "idx_trials_areas_code",
                "CREATE INDEX IF NOT EXISTS idx_trials_areas_code ON trials_areas(code)",
            ),
        ]:
            try:
                db.execute_and_commit(index_sql)
                logger.info("  索引 %s 创建成功", index_name)
            except Exception as e:  # noqa: BLE001
                logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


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

    # 创建普通索引
    for index_name, index_sql in [
        (
            "idx_trials_institution_names_category",
            "CREATE INDEX IF NOT EXISTS idx_trials_institution_names_category "
            "ON trials_institution_names(category)",
        ),
        (
            "idx_trials_institution_names_source",
            "CREATE INDEX IF NOT EXISTS idx_trials_institution_names_source "
            "ON trials_institution_names(source)",
        ),
        (
            "idx_trials_institution_names_third_party_id",
            "CREATE INDEX IF NOT EXISTS idx_trials_institution_names_third_party_id "
            "ON trials_institution_names(third_party_id)",
        ),
    ]:
        try:
            db.execute_and_commit(index_sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_trials_benchmark_institutions_table(
    db: SQLiteClient, logger: logging.Logger
) -> None:
    """创建 trials_benchmark_institutions 表(如果不存在)."""
    table_name = "trials_benchmark_institutions"

    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS trials_benchmark_institutions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        clean_name TEXT,
        aliases TEXT,
        country TEXT,
        province TEXT,
        city TEXT,
        district TEXT,
        address TEXT,
        is_manual INTEGER NOT NULL DEFAULT 0,
        created_at TEXT DEFAULT (datetime('now')),
        updated_at TEXT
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

    # 常用索引：名称（唯一）、地区组合
    indexes = [
        (
            "idx_tbi_name_unique",
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_tbi_name_unique "
            "ON trials_benchmark_institutions(name)",
        ),
        (
            "idx_tbi_region",
            "CREATE INDEX IF NOT EXISTS idx_tbi_region "
            "ON trials_benchmark_institutions(country, province, city, district)",
        ),
    ]
    for index_name, sql in indexes:
        try:
            db.execute_and_commit(sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_trials_institution_similarity_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 trials_institution_similarity 表(如果不存在)，并创建必要索引。"""
    table_name = "trials_institution_similarity"

    table_exists_before = db.table_exists(table_name)
    if table_exists_before:
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)

    create_table_sql = """
    CREATE TABLE IF NOT EXISTS trials_institution_similarity (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_name TEXT NOT NULL,
        source_name_len INTEGER,
        source_province TEXT,
        source_city TEXT,
        source_district TEXT,
        target_name TEXT NOT NULL,
        target_name_len INTEGER,
        target_province TEXT,
        target_city TEXT,
        target_district TEXT,
        similarity REAL,
        source TEXT,
        third_party_id TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP,
        target_id INTEGER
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
    indexes = [
        (
            f"idx_{table_name}_third_party_id",
            f"CREATE INDEX IF NOT EXISTS idx_{table_name}_third_party_id "
            f"ON {table_name}(third_party_id)",
        ),
        (
            f"idx_{table_name}_source_name",
            f"CREATE INDEX IF NOT EXISTS idx_{table_name}_source_name "
            f"ON {table_name}(source_name)",
        ),
        (
            f"idx_{table_name}_target_name",
            f"CREATE INDEX IF NOT EXISTS idx_{table_name}_target_name "
            f"ON {table_name}(target_name)",
        ),
        (
            f"idx_{table_name}_target_id",
            f"CREATE INDEX IF NOT EXISTS idx_{table_name}_target_id "
            f"ON {table_name}(target_id)",
        ),
    ]
    for index_name, sql in indexes:
        try:
            db.execute_and_commit(sql)
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


table_creators = [
    create_trials_areas_table,
    create_trials_institution_names_table,
    create_trials_benchmark_institutions_table,
    create_trials_institution_similarity_table,
]
