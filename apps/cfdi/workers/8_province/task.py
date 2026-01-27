"""CFDI 省份补全单任务逻辑

通过拼接地址补全省份信息。处理本区间内记录。
"""

import logging
from contextlib import closing
from typing import List

from tqdm import tqdm

from common.sqlite import DatabaseConfig, SQLiteClient
from database.institution import (
    get_area_info_by_district,
    update_institution_province_city_district,
)
from utils.address import parse_address


def _try_parse_from_other_address(
    institution_name: str,
    other_address: str,
    registration_number: str,
    logger: logging.Logger,
) -> tuple[str | None, str | None, str | None]:
    """尝试使用 other_address 解析地址

    Args:
        institution_name: 机构名称
        other_address: 其他地址
        registration_number: 注册号（用于日志）
        logger: 日志对象

    Returns:
        tuple[str | None, str | None, str | None]: (province, city, district)，如果解析失败返回 (None, None, None)
    """
    if not other_address or not other_address.strip():
        return None, None, None

    combined_other_address = f"{institution_name}{other_address}".strip()
    if not combined_other_address:
        return None, None, None

    province_other, city_other, district_other = parse_address(combined_other_address)

    if province_other and province_other.strip():
        logger.debug(
            "  使用 other_address 解析成功: registration_number=%s, province=%s, city=%s, district=%s",
            registration_number,
            province_other,
            city_other,
            district_other,
        )
        return province_other, city_other, district_other

    return None, None, None


def _try_parse_from_address(
    institution_name: str,
    address: str,
    registration_number: str,
    logger: logging.Logger,
) -> tuple[str | None, str | None, str | None] | None:
    """尝试使用 institution_name + address 解析地址

    Args:
        institution_name: 机构名称
        address: 地址
        registration_number: 注册号（用于日志）
        logger: 日志对象

    Returns:
        tuple[str | None, str | None, str | None] | None: (province, city, district)，如果拼接地址为空返回 None
    """
    combined_address = f"{institution_name}{address}".strip()

    if not combined_address:
        logger.warning("  拼接地址为空: registration_number=%s", registration_number)
        return None

    province_addr, city_addr, district_addr = parse_address(combined_address)

    if province_addr and province_addr.strip():
        logger.debug(
            "  使用 address 解析成功: registration_number=%s, province=%s, city=%s, district=%s",
            registration_number,
            province_addr,
            city_addr,
            district_addr,
        )
        return province_addr, city_addr, district_addr

    return None, None, None


def _try_query_from_map_areas(
    address: str,
    registration_number: str,
    db: SQLiteClient,
    logger: logging.Logger,
) -> tuple[str | None, str | None, str | None]:
    """尝试从 map_areas 表查询省市区信息

    Args:
        address: 地址
        registration_number: 注册号（用于日志）
        db: 数据库客户端
        logger: 日志对象

    Returns:
        tuple[str | None, str | None, str | None]: (province, city, district)，如果查询失败返回 (None, None, None)
    """
    if not address or "市" not in address:
        return None, None, None

    parts = address.split("市", 1)
    if not parts or not parts[0]:
        return None, None, None

    district_keyword = (parts[0].strip() + "市").strip()
    if not district_keyword:
        return None, None, None

    map_row = get_area_info_by_district(db, district_keyword)
    if not map_row:
        return None, None, None

    province = map_row.get("province") or ""
    city = map_row.get("city") or ""
    district = map_row.get("district") or ""

    logger.debug(
        "  从 map_areas 查询成功: registration_number=%s, district_keyword=%s, province=%s, city=%s, district=%s",
        registration_number,
        district_keyword,
        province,
        city,
        district,
    )

    return province, city, district


def _process_single_province(
    row: dict,
    db: SQLiteClient,
    logger: logging.Logger,
) -> None:
    """处理单条省份补全：依次用 other_address、address、map_areas 解析并更新。

    Args:
        row: 含 registration_number, institution_name, address, other_address
        db: 数据库连接
        logger: 日志对象

    Raises:
        ValueError: 拼接地址为空无法解析时
        Exception: 其他解析或更新失败时，由 task 的循环统一处理。
    """
    registration_number = row["registration_number"]
    institution_name = row.get("institution_name") or ""
    address = row.get("address") or ""
    other_address = row.get("other_address") or ""

    province = None
    city = None
    district = None

    province_other, city_other, district_other = _try_parse_from_other_address(
        institution_name, other_address, registration_number, logger
    )
    if province_other:
        province = province_other
        city = city_other
        district = district_other

    if not province or province.strip() == "":
        result = _try_parse_from_address(
            institution_name, address, registration_number, logger
        )
        if result is None:
            raise ValueError("拼接地址为空")

        province_addr, city_addr, district_addr = result
        if province_addr:
            province = province_addr
            city = city_addr if (city_addr and city_addr.strip()) else city
            district = district_addr if (district_addr and district_addr.strip()) else district

    if not province or province.strip() == "":
        province_map, city_map, district_map = _try_query_from_map_areas(
            address, registration_number, db, logger
        )
        if province_map:
            province = province_map
            city = city_map
            district = district_map

    update_institution_province_city_district(
        db, registration_number, province or "", city or "", district or ""
    )
    logger.debug(
        "  地址补全成功: registration_number=%s, province=%s, city=%s, district=%s",
        registration_number, province, city, district,
    )


def task(
    slice: List[dict],
    database_path: str,
    use_wal_mode: bool,
    busy_timeout_ms: int,
    logger: logging.Logger,
    thread_id: int,
) -> tuple[int, int]:
    """处理指定区间内的省份补全记录（单个线程的执行逻辑，由 run.py 的线程池调用）

    本线程内创建独立进度条，不入参。

    Args:
        slice: 本区间记录列表，每项为 dict，含 registration_number, institution_name, address, other_address
        database_path: 数据库路径
        use_wal_mode: 是否使用 WAL 模式
        busy_timeout_ms: 忙等待超时毫秒
        logger: 日志对象
        thread_id: 线程编号

    Returns:
        tuple[int, int]: (成功数量, 失败数量)
    """
    config = DatabaseConfig()
    config.use_wal_mode = use_wal_mode
    config.create_if_not_exists = False
    config.busy_timeout_ms = busy_timeout_ms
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
        with closing(SQLiteClient(database_path, config)) as db:
            for row in slice:
                try:
                    _process_single_province(row, db, logger)
                    success_count += 1
                except Exception as e:
                    error_count += 1
                    logger.error(
                        "  地址补全失败: registration_number=%s, error=%s",
                        row.get("registration_number"),
                        e,
                        exc_info=True,
                    )
                thread_pbar.update(1)
        return (success_count, error_count)
    finally:
        thread_pbar.close()
