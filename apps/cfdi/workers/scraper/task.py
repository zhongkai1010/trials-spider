"""CFDI 数据抓取单任务逻辑

负责从 API 获取药物或医疗器械临床试验机构备案数据并保存到数据库。
"""

import configparser
import logging
import sqlite3
from contextlib import closing
from datetime import datetime
from typing import Tuple

from common.sqlite import DatabaseConfig, SQLiteClient
from database.institution import batch_insert_or_update_cfdi_institutions
from utils.net import post_request


def task_drug(
    config: configparser.ConfigParser,
    database_path: str,
    use_wal_mode: bool,
    start_page: int,
    page_size: int,
    logger: logging.Logger,
) -> Tuple[int, int]:
    """采集药物临床试验机构备案数据

    Args:
        config: 配置对象
        database_path: 数据库路径
        use_wal_mode: 是否使用 WAL 模式
        start_page: 起始页数
        page_size: 每页数量
        logger: 日志对象

    Returns:
        Tuple[int, int]: (插入数量, 更新数量)
    """
    # 创建数据库连接
    config_db = DatabaseConfig(use_wal_mode=use_wal_mode, create_if_not_exists=True)

    try:
        with closing(SQLiteClient(database_path, config_db)) as db:
            # 发送请求获取数据
            result = post_request(
                config,
                logger,
                data={
                    "recordNo": "",
                    "compName": "",
                    "attributionArea": "",
                    "profId": "",
                    "prof": "",
                    "profperson": "",
                    "pageSize": page_size,
                    "curPage": start_page,
                    "sortName": "",
                    "sortOrder": "",
                },
                params={
                    "method": "handle06",
                    "_dt": datetime.now().strftime("%Y%m%d%H%M%S"),
                },
            )

            if not isinstance(result, dict) or not result.get("success"):
                logger.error("  药物数据请求返回格式错误")
                return 0, 0

            # 处理返回的数据
            data_list = result.get("data", [])
            if not data_list:
                logger.info(
                    "  药物数据采集完成，起始页 = %d，每页数量 = %d，无数据",
                    start_page,
                    page_size,
                )
                return 0, 0

            # 批量插入或更新数据
            insert_count, update_count = batch_insert_or_update_cfdi_institutions(db, data_list)

            logger.info(
                "  药物数据采集完成，起始页 = %d，每页数量 = %d，插入 = %d，更新 = %d",
                start_page,
                page_size,
                insert_count,
                update_count,
            )

            return insert_count, update_count

    except sqlite3.Error as e:
        logger.error("  数据库操作失败: %s", e, exc_info=True)
        raise
    except Exception as e:
        logger.error("  药物数据采集失败: %s", e, exc_info=True)
        raise


def task_medical_device(
    config: configparser.ConfigParser,
    database_path: str,
    use_wal_mode: bool,
    start_page: int,
    page_size: int,
    logger: logging.Logger,
) -> Tuple[int, int]:
    """采集医疗器械临床试验机构备案数据

    Args:
        config: 配置对象
        database_path: 数据库路径
        use_wal_mode: 是否使用 WAL 模式
        start_page: 起始页数
        page_size: 每页数量
        logger: 日志对象

    Returns:
        Tuple[int, int]: (插入数量, 更新数量)
    """
    # 创建数据库连接
    config_db = DatabaseConfig(use_wal_mode=use_wal_mode, create_if_not_exists=True)

    try:
        with closing(SQLiteClient(database_path, config_db)) as db:
            # 发送请求获取数据
            result = post_request(
                config,
                logger,
                data={
                    "recordNo": "",
                    "compName": "",
                    "attributionArea": "",
                    "profId": "",
                    "prof": "",
                    "profperson": "",
                    "pageSize": page_size,
                    "curPage": start_page,
                    "sortName": "",
                    "sortOrder": "",
                },
                params={
                    "method": "handle05",
                    "_dt": datetime.now().strftime("%Y%m%d%H%M%S"),
                },
            )

            if not isinstance(result, dict) or not result.get("success"):
                logger.error("  医疗器械数据请求返回格式错误")
                return 0, 0

            # 处理返回的数据
            data_list = result.get("data", [])
            if not data_list:
                logger.info(
                    "  医疗器械数据采集完成，起始页 = %d，每页数量 = %d，无数据",
                    start_page,
                    page_size,
                )
                return 0, 0

            # 批量插入或更新数据
            insert_count, update_count = batch_insert_or_update_cfdi_institutions(db, data_list)

            logger.info(
                "  医疗器械数据采集完成，起始页 = %d，每页数量 = %d，插入 = %d，更新 = %d",
                start_page,
                page_size,
                insert_count,
                update_count,
            )

            return insert_count, update_count

    except sqlite3.Error as e:
        logger.error("  数据库操作失败: %s", e, exc_info=True)
        raise
    except Exception as e:
        logger.error("  医疗器械数据采集失败: %s", e, exc_info=True)
        raise
