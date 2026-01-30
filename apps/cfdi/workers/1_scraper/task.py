"""CFDI 数据抓取单任务逻辑

负责从 API 获取药物或医疗器械临床试验机构备案数据并保存到数据库。
"""

import logging
import sqlite3
from contextlib import closing
from datetime import datetime
from typing import Dict, Tuple

from common.database import DatabaseConfig, SQLiteClient
from common.http import post_request
from database.institution import batch_insert_cfdi_institutions
from utils.types import ScraperConfig


def _api_headers_from_scraper(scraper_config: ScraperConfig) -> Dict[str, str]:
    """从 scraper_config 构建 API 请求头。"""
    headers = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
        "X-Requested-With": "XMLHttpRequest",
    }
    if scraper_config.user_agent:
        headers["User-Agent"] = scraper_config.user_agent
    if scraper_config.referer:
        headers["Referer"] = scraper_config.referer
    return headers


def task_drug(
    scraper_config: ScraperConfig,
    database_config: DatabaseConfig,
    logger: logging.Logger,
) -> Tuple[int, int]:
    """采集药物临床试验机构备案数据

    Args:
        scraper_config: 抓取配置（URL、分页、超时等）
        database_config: 数据库配置
        logger: 日志对象

    Returns:
        Tuple[int, int]: (插入数量, 更新数量)
    """
    api_headers = _api_headers_from_scraper(scraper_config)

    try:
        with closing(SQLiteClient(database_config.database_path, database_config)) as db:
            result = post_request(
                url=scraper_config.base_url,
                logger=logger,
                data={
                    "pageSize": scraper_config.drug_page_size,
                    "curPage": scraper_config.drug_start_page,
                },
                params={
                    "method": "handle06",
                    "_dt": datetime.now().strftime("%Y%m%d%H%M%S"),
                },
                headers=api_headers,
                timeout=scraper_config.timeout,
                retry_count=scraper_config.retry_count,
                request_delay=scraper_config.request_delay,
            )

            if not isinstance(result, dict) or not result.get("success"):
                logger.error("  药物数据请求返回格式错误")
                return 0, 0

            data_list = result.get("data", [])
            if not data_list:
                logger.info(
                    "  药物数据采集完成，起始页 = %d，每页数量 = %d，无数据",
                    scraper_config.drug_start_page,
                    scraper_config.drug_page_size,
                )
                return 0, 0

            insert_count, skip_count = batch_insert_cfdi_institutions(db, data_list)

            logger.info(
                "  药物数据采集完成，起始页 = %d，每页数量 = %d，插入 = %d，跳过 = %d",
                scraper_config.drug_start_page,
                scraper_config.drug_page_size,
                insert_count,
                skip_count,
            )

            return insert_count, skip_count

    except sqlite3.Error as e:
        logger.error("  数据库操作失败: %s", e, exc_info=True)
        raise
    except Exception as e:
        logger.error("  药物数据采集失败: %s", e, exc_info=True)
        raise


def task_medical_device(
    scraper_config: ScraperConfig,
    database_config: DatabaseConfig,
    logger: logging.Logger,
) -> Tuple[int, int]:
    """采集医疗器械临床试验机构备案数据

    Args:
        scraper_config: 抓取配置（URL、分页、超时等）
        database_config: 数据库配置
        logger: 日志对象

    Returns:
        Tuple[int, int]: (插入数量, 更新数量)
    """
    api_headers = _api_headers_from_scraper(scraper_config)

    try:
        with closing(SQLiteClient(database_config.database_path, database_config)) as db:
            result = post_request(
                url=scraper_config.base_url,
                logger=logger,
                data={
                    "pageSize": scraper_config.medical_page_size,
                    "curPage": scraper_config.medical_start_page,
                },
                params={
                    "method": "handle05",
                    "_dt": datetime.now().strftime("%Y%m%d%H%M%S"),
                },
                headers=api_headers,
                timeout=scraper_config.timeout,
                retry_count=scraper_config.retry_count,
                request_delay=scraper_config.request_delay,
            )

            if not isinstance(result, dict) or not result.get("success"):
                logger.error("  医疗器械数据请求返回格式错误")
                return 0, 0

            data_list = result.get("data", [])
            if not data_list:
                logger.info(
                    "  医疗器械数据采集完成，起始页 = %d，每页数量 = %d，无数据",
                    scraper_config.medical_start_page,
                    scraper_config.medical_page_size,
                )
                return 0, 0

            insert_count, skip_count = batch_insert_cfdi_institutions(db, data_list)

            logger.info(
                "  医疗器械数据采集完成，起始页 = %d，每页数量 = %d，插入 = %d，跳过 = %d",
                scraper_config.medical_start_page,
                scraper_config.medical_page_size,
                insert_count,
                skip_count,
            )

            return insert_count, skip_count

    except sqlite3.Error as e:
        logger.error("  数据库操作失败: %s", e, exc_info=True)
        raise
    except Exception as e:
        logger.error("  医疗器械数据采集失败: %s", e, exc_info=True)
        raise
