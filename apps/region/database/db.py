"""Regions 数据库初始化与表结构.

供 common.worker.run_with_database 使用的表创建函数在此定义.
"""

import logging
from typing import List

from common.database import SQLiteClient, TableCreator


def create_region_xzqh_mca_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 region_xzqh_mca 表（如果不存在）。省/地/县、驻地、级别、类型、人口、面积、区号、邮编、行政区划代码。"""
    table_name = "region_xzqh_mca"
    if db.table_exists(table_name):
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS region_xzqh_mca (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            province TEXT,
            prefecture TEXT,
            county TEXT,
            seat TEXT,
            admin_level TEXT,
            type TEXT,
            population TEXT,
            area TEXT,
            area_code TEXT,
            postal_code TEXT,
            admin_division_code TEXT,
            is_sync INTEGER NOT NULL DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (province, prefecture, county, seat, admin_level, type, population, area, area_code, postal_code, admin_division_code)
        )
        """
        db.initialize_table(create_table_sql, table_name, if_not_exists=True)
        logger.info("  表 %s 创建成功", table_name)
    # 创建索引
    for index_sql, index_name in [
        (
            "CREATE INDEX IF NOT EXISTS idx_region_xzqh_mca_province ON region_xzqh_mca(province)",
            "idx_region_xzqh_mca_province",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_region_xzqh_mca_admin_division_code "
            "ON region_xzqh_mca(admin_division_code)",
            "idx_region_xzqh_mca_admin_division_code",
        ),
    ]:
        try:
            db.execute(index_sql)
            db.commit()
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_region_dmfw_mca_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 region_dmfw_mca 表（如果不存在）。字段：code、level、type、省/市/区/街道。
    唯一约束：仅 code（表内 code 唯一，插入时重复 code 由 INSERT OR IGNORE 跳过）。
    """
    table_name = "region_dmfw_mca"
    if not db.table_exists(table_name):
        logger.info("  表 %s 不存在，将创建", table_name)
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS region_dmfw_mca (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE,
            level TEXT,
            type TEXT,
            province TEXT,
            city TEXT,
            district TEXT,
            street TEXT,
            is_sync INTEGER NOT NULL DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """
        db.initialize_table(create_table_sql, table_name, if_not_exists=True)
    else:
        logger.info("  表 %s 已存在", table_name)
        db.execute("DROP INDEX IF EXISTS idx_region_dmfw_mca_pcds")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_region_dmfw_mca_code ON region_dmfw_mca (code)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_region_dmfw_mca_region ON region_dmfw_mca(province, city, district)")
    db.commit()
    logger.info("  表 %s 就绪", table_name)


def create_region_country_code_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 region_country_code 表（如果不存在）。中文/英文简称、ISO 2/3、数字代码、电话区号、域名后缀、备注、图标及基础字段。"""
    table_name = "region_country_code"
    if db.table_exists(table_name):
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS region_country_code (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name_zh TEXT,
            name_en TEXT,
            iso2 TEXT,
            iso3 TEXT,
            numeric_code TEXT,
            phone_code TEXT,
            domain_suffix TEXT,
            remark TEXT,
            icon TEXT,
            is_sync INTEGER NOT NULL DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """
        db.initialize_table(create_table_sql, table_name, if_not_exists=True)
        logger.info("  表 %s 创建成功", table_name)
    # 创建唯一索引和普通索引
    for index_sql, index_name in [
        (
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_region_country_code_iso2 ON region_country_code(iso2)",
            "idx_region_country_code_iso2",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_region_country_code_iso3 ON region_country_code(iso3)",
            "idx_region_country_code_iso3",
        ),
        (
            "CREATE INDEX IF NOT EXISTS idx_region_country_code_numeric_code ON region_country_code(numeric_code)",
            "idx_region_country_code_numeric_code",
        ),
    ]:
        try:
            db.execute(index_sql)
            db.commit()
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)


def create_region_unified_flat_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 region_standard_flat 表（如果不存在）并创建唯一索引与查询索引。"""
    table_name = "region_standard_flat"
    if db.table_exists(table_name):
        logger.info("  表 %s 已存在", table_name)
    else:
        logger.info("  表 %s 不存在，将创建", table_name)
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS region_standard_flat (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            target_name TEXT,
            target_level TEXT,
            ad_code TEXT,
            country_name TEXT,
            province_name TEXT,
            city_name TEXT,
            district_name TEXT,
            street_name TEXT,
            full_path TEXT,
            search_keywords TEXT,
            iso2_code TEXT,
            iso3_code TEXT,
            postal_code TEXT,
            source_type TEXT,
            admin_type TEXT,
            is_sync INTEGER NOT NULL DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """
        db.initialize_table(create_table_sql, table_name, if_not_exists=True)
        logger.info("  表 %s 创建成功", table_name)

    # 唯一索引：路径五元组，供 ON CONFLICT 使用；允许 (target_name, target_level) 重复
    for index_sql, index_name in [
        (
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_region_unified_flat_path "
            "ON region_standard_flat(country_name, province_name, city_name, district_name, street_name)",
            "idx_region_unified_flat_path",
        ),
    ]:
        try:
            db.execute(index_sql)
            db.commit()
            logger.info("  索引 %s 创建成功", index_name)
        except Exception as e:  # noqa: BLE001
            logger.debug("  索引 %s 已存在或创建跳过: %s", index_name, e)
    logger.info("  表 %s 就绪", table_name)


# 表创建函数列表
table_creators: List[TableCreator] = [
    create_region_xzqh_mca_table,
    create_region_dmfw_mca_table,
    create_region_country_code_table,
    create_region_unified_flat_table,
]
