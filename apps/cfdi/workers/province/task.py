"""CFDI 省份补全单任务逻辑

通过拼接地址补全省份信息。
"""

import logging
import sqlite3
from contextlib import closing

from tqdm import tqdm

from common.sqlite import DatabaseConfig, SQLiteClient
from database.institution import (
    get_area_info_by_district,
    get_institutions_without_province,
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

    # 拼接 institution_name 和 other_address
    combined_other_address = f"{institution_name}{other_address}".strip()
    if not combined_other_address:
        return None, None, None

    # 解析地址
    province_other, city_other, district_other = parse_address(combined_other_address)

    # 如果解析成功，返回解析结果
    if province_other and province_other.strip():
        logger.debug(
            f"使用 other_address 解析成功: registration_number={registration_number}, "
            f"province={province_other}, city={city_other}, district={district_other}"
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
    # 拼接 institution_name 和 address
    combined_address = f"{institution_name}{address}".strip()

    if not combined_address:
        logger.warning(f"拼接地址为空: registration_number={registration_number}")
        return None

    # 解析地址
    province_addr, city_addr, district_addr = parse_address(combined_address)

    # 如果解析成功，返回解析结果
    if province_addr and province_addr.strip():
        logger.debug(
            f"使用 address 解析成功: registration_number={registration_number}, "
            f"province={province_addr}, city={city_addr}, district={district_addr}"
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

    # 按"市"分割，取"市"前面的部分，然后加上"市"作为搜索关键词
    # 例如：祁阳市龙山街道办事处民生路168号 -> 祁阳市
    parts = address.split("市", 1)
    if not parts or not parts[0]:
        return None, None, None

    district_keyword = (parts[0].strip() + "市").strip()
    if not district_keyword:
        return None, None, None

    # 查询 map_areas 表，匹配 district 字段
    map_row = get_area_info_by_district(db, district_keyword)
    if not map_row:
        return None, None, None

    province = map_row.get("province") or ""
    city = map_row.get("city") or ""
    district = map_row.get("district") or ""

    logger.debug(
        f"从 map_areas 查询成功: registration_number={registration_number}, "
        f"district_keyword={district_keyword}, "
        f"province={province}, city={city}, district={district}"
    )

    return province, city, district


def task(
    database_path: str,
    use_wal_mode: bool,
    logger: logging.Logger,
    busy_timeout_ms: int = 30000,
) -> tuple[int, int]:
    """补全 province 为空字符串的记录的省市区信息

    从数据库读取 province 为空字符串的记录，将 institution_name 和 address 拼接后
    调用 parse_address 解析省市区，并更新到数据库。

    Args:
        database_path: 数据库路径
        use_wal_mode: 是否使用 WAL 模式
        logger: 日志对象
        busy_timeout_ms: 数据库锁定等待超时（毫秒）

    Returns:
        tuple[int, int]: (成功数量, 失败数量)
    """
    # 创建数据库连接
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
        busy_timeout_ms=busy_timeout_ms,
    )

    success_count = 0
    error_count = 0

    try:
        with closing(SQLiteClient(database_path, config)) as db:
            # 查询 province 为空字符串的记录
            rows = get_institutions_without_province(db)
            total_count = len(rows)

            if total_count == 0:
                logger.info("没有需要补全的地址记录")
                return 0, 0

            logger.info("需要补全的地址记录读取完成，总数 = %d", total_count)

            # 创建进度条
            pbar = tqdm(
                total=total_count,
                desc="补全地址",
                unit="条",
                ncols=120,
                position=0,
                leave=True,
            )

            try:
                # 遍历每条记录
                for row in rows:
                    registration_number = row["registration_number"]
                    institution_name = row["institution_name"] or ""
                    address = row["address"] or ""
                    other_address = row.get("other_address") or ""

                    try:
                        province = None
                        city = None
                        district = None

                        # 步骤1: 先尝试使用 other_address 解析地址
                        province_other, city_other, district_other = (
                            _try_parse_from_other_address(
                                institution_name,
                                other_address,
                                registration_number,
                                logger,
                            )
                        )
                        if province_other:
                            province = province_other
                            city = city_other
                            district = district_other

                        # 步骤2: 如果 province 还是空，尝试使用 institution_name + address 解析
                        if not province or province.strip() == "":
                            result = _try_parse_from_address(
                                institution_name,
                                address,
                                registration_number,
                                logger,
                            )
                            if result is None:
                                # 拼接地址为空，跳过该记录
                                error_count += 1
                                pbar.update(1)
                                continue

                            province_addr, city_addr, district_addr = result
                            if province_addr:
                                province = province_addr
                                city = (
                                    city_addr
                                    if city_addr and city_addr.strip()
                                    else city
                                )
                                district = (
                                    district_addr
                                    if district_addr and district_addr.strip()
                                    else district
                                )

                        # 步骤3: 如果 province 还是空，尝试从 map_areas 表查询
                        if not province or province.strip() == "":
                            province_map, city_map, district_map = (
                                _try_query_from_map_areas(
                                    address,
                                    registration_number,
                                    db,
                                    logger,
                                )
                            )
                            if province_map:
                                province = province_map
                                city = city_map
                                district = district_map

                        # 更新数据库
                        update_institution_province_city_district(
                            db,
                            registration_number,
                            province or "",
                            city or "",
                            district or "",
                        )

                        success_count += 1
                        logger.debug(
                            f"地址补全成功: registration_number={registration_number}, "
                            f"province={province}, city={city}, district={district}"
                        )

                    except Exception as e:
                        error_count += 1
                        logger.error(
                            f"地址补全失败: registration_number={registration_number}, error={e}",
                            exc_info=True,
                        )

                    # 更新进度条
                    pbar.update(1)

            finally:
                pbar.close()

    except sqlite3.Error as e:
        logger.error(f"数据库操作失败: {e}", exc_info=True)
        raise
    except KeyboardInterrupt:
        logger.warning("\n" + "=" * 60)
        logger.warning("收到中断信号（Ctrl+C）")
        logger.warning("=" * 60)
        raise

    return success_count, error_count
