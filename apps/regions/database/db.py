"""Regions 数据库初始化与表结构.

供 common.worker.run_with_database 使用的表创建函数在此定义.
"""

import logging
from typing import List

from common.database import SQLiteClient, TableCreator


def create_regions_xzqh_mca_table(db: SQLiteClient, logger: logging.Logger) -> None:
    """创建 regions_xzqh_mca 表（如果不存在）。省级/地级/县级及编码、驻地、行政级别、类型、人口、面积。"""
    table_name = "regions_xzqh_mca"
    if db.table_exists(table_name):
        logger.info("  表 %s 已存在", table_name)
        return
    logger.info("  表 %s 不存在，将创建", table_name)
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS regions_xzqh_mca (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        province TEXT,
        province_code TEXT,
        prefecture TEXT,
        prefecture_code TEXT,
        county TEXT,
        county_code TEXT,
        seat TEXT,
        admin_level TEXT,
        type TEXT,
        population TEXT,
        area TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE (province, province_code, prefecture, prefecture_code, county, county_code, seat, admin_level, type, population, area)
    )
    """
    db.initialize_table(create_table_sql, table_name, if_not_exists=True)
    logger.info("  表 %s 创建成功", table_name)


# 表创建函数列表
table_creators: List[TableCreator] = [
    create_regions_xzqh_mca_table,
]
