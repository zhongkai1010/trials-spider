"""CFDI 地址解析单任务逻辑

负责处理本区间内的地址记录：解析地址字段并更新省市区信息。
"""

import logging
from contextlib import closing
from typing import List

from tqdm import tqdm

from common.address_types import RegionJson
from common.address_region import parse_address_with_region_json
from common.database import SQLiteClient
from database.institution import update_institution_province_city_district
from utils.types import AddressConfig


def _process_single_address(
    registration_number: str,
    address: str,
    region_data: RegionJson,
    db: SQLiteClient,
    logger: logging.Logger,
) -> None:
    """处理单条地址：解析并更新省市区。

    Args:
        registration_number: 备案号
        address: 地址字符串
        db: 数据库连接
        logger: 日志对象

    Raises:
        异常不在此捕获，由 task 的循环统一处理。
    """
    province, city, district = parse_address_with_region_json(address, region_data)
    update_institution_province_city_district(
        db,
        registration_number,
        province or "",
        city or "",
        district or "",
    )
    logger.debug(
        "  地址解析成功: registration_number=%s, province=%s, city=%s, district=%s",
        registration_number,
        province,
        city,
        district,
    )


def task(
    slice: List[dict],
    address_config: AddressConfig,
    region_data: RegionJson,
    logger: logging.Logger,
    thread_id: int,
) -> tuple[int, int]:
    """处理指定区间内的地址记录（单个线程的执行逻辑，由 run.py 的线程池调用）

    本线程内创建独立进度条，不入参。

    Args:
        slice: 本区间记录列表，每项为 dict，含 registration_number、address
        address_config: 地址解析配置（含数据库等）
        logger: 日志对象
        thread_id: 线程编号

    Returns:
        tuple[int, int]: (成功数量, 失败数量)
    """
    success_count = 0
    error_count = 0
    thread_pbar = tqdm(
        total=len(slice),
        desc=f"线程{thread_id}",
        unit="条",
        ncols=120,
        position=thread_id - 1,
        leave=True,
    )
    try:
        with closing(SQLiteClient(address_config.database_path, address_config)) as db:
            for row in slice:
                try:
                    _process_single_address(
                        row["registration_number"],
                        row["address"],
                        region_data,
                        db,
                        logger,
                    )
                    success_count += 1
                except Exception as e:
                    error_count += 1
                    logger.error(
                        "  地址解析失败: registration_number=%s, error=%s",
                        row["registration_number"],
                        e,
                        exc_info=True,
                    )
                thread_pbar.update(1)
        return (success_count, error_count)
    finally:
        thread_pbar.close()
