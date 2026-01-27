"""CFDI 地理编码单任务逻辑

通过腾讯地图 API 补全省市区信息。
"""

import logging
import sqlite3
import time
from contextlib import closing
from typing import Optional

import requests
from tqdm import tqdm

from common.sqlite import DatabaseConfig, SQLiteClient
from database.institution import (
    get_institutions_without_city_or_district,
    update_institution_province_city_district,
)

# 腾讯地图 API 配置
TENCENT_MAP_API_KEY = "2E3BZ-7KDWX-NZ34R-7GXUH-AFPT7-XEBBZ"
TENCENT_MAP_API_URL = "https://apis.map.qq.com/ws/geocoder/v1/"


def _call_geocoder_api(
    address: str, logger: logging.Logger, timeout: int = 10
) -> Optional[dict]:
    """调用腾讯地图地理编码 API

    Args:
        address: 地址字符串
        logger: 日志对象
        timeout: 请求超时时间（秒），默认 10 秒

    Returns:
        dict | None: API 返回的 result 字典，如果请求失败返回 None
    """
    if not address or not address.strip():
        return None

    try:
        params = {
            "key": TENCENT_MAP_API_KEY,
            "address": address.strip(),
        }
        response = requests.get(TENCENT_MAP_API_URL, params=params, timeout=timeout)
        response.raise_for_status()

        data = response.json()

        # 检查 API 返回状态
        if data.get("status") != 0:
            error_message = data.get("message", "未知错误")
            logger.warning(
                f"API 返回错误: status={data.get('status')}, message={error_message}"
            )
            return None

        # 返回 result 部分
        result = data.get("result")
        if not result:
            logger.warning(f"API 返回结果为空: address={address}")
            return None

        return result

    except requests.exceptions.Timeout:
        logger.warning(f"API 请求超时: address={address}, timeout={timeout}")
        return None
    except requests.exceptions.RequestException as e:
        logger.error(f"API 请求失败: address={address}, error={e}", exc_info=True)
        return None
    except Exception as e:
        logger.error(f"解析 API 响应失败: address={address}, error={e}", exc_info=True)
        return None


def _extract_address_components(
    result: dict, logger: logging.Logger
) -> tuple[str | None, str | None, str | None]:
    """从 API 返回结果中提取省市区信息

    Args:
        result: API 返回的 result 字典
        logger: 日志对象

    Returns:
        tuple[str | None, str | None, str | None]: (province, city, district)
    """
    address_components = result.get("address_components")
    if not address_components:
        return None, None, None

    province = address_components.get("province")
    city = address_components.get("city")
    district = address_components.get("district")

    # 转换为字符串，如果为 None 则返回空字符串
    province = province.strip() if province else None
    city = city.strip() if city else None
    district = district.strip() if district else None

    # 如果 province 为空字符串，使用 city 的值
    if not province or province == "":
        if city:
            province = city

    return province, city, district


def task(
    database_path: str,
    use_wal_mode: bool,
    logger: logging.Logger,
    request_delay: float = 0.1,
    busy_timeout_ms: int = 30000,
) -> tuple[int, int]:
    """通过腾讯地图 API 补全 province、city 或 district 为空字符串的记录的省市区信息

    从数据库读取 province、city 或 district 为空字符串的记录，调用腾讯地图 API 进行地址解析，
    并更新省市区信息到数据库。

    Args:
        database_path: 数据库路径
        use_wal_mode: 是否使用 WAL 模式
        logger: 日志对象
        request_delay: 请求延迟（秒），避免请求过于频繁，默认 0.1 秒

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
            # 查询 province、city 或 district 为空字符串的记录
            rows = get_institutions_without_city_or_district(db)
            total_count = len(rows)

            if total_count == 0:
                logger.info("没有需要补全的地址记录")
                return 0, 0

            logger.info("需要补全的地址记录读取完成，总数 = %d", total_count)

            # 创建进度条
            pbar = tqdm(
                total=total_count,
                desc="地理编码补全",
                unit="条",
                ncols=120,
                position=0,
                leave=True,
            )

            try:
                # 遍历每条记录
                for row in rows:
                    registration_number = row["registration_number"]
                    address = row["address"] or ""

                    try:
                        # 调用 API 获取地址信息
                        result = _call_geocoder_api(address, logger)
                        if not result:
                            error_count += 1
                            logger.debug(
                                f"API 调用失败或返回为空: registration_number={registration_number}, address={address}"
                            )
                            pbar.update(1)
                            if request_delay > 0:
                                time.sleep(request_delay)
                            continue

                        # 提取省市区信息
                        province, city, district = _extract_address_components(
                            result, logger
                        )

                        # 如果提取失败，记录错误
                        if not province and not city and not district:
                            error_count += 1
                            logger.debug(
                                f"无法从 API 结果中提取省市区信息: registration_number={registration_number}, address={address}"
                            )
                            pbar.update(1)
                            if request_delay > 0:
                                time.sleep(request_delay)
                            continue

                        # 更新数据库（地理编码补全的省市区信息标记为手动更新）
                        update_institution_province_city_district(
                            db,
                            registration_number,
                            province or "",
                            city or "",
                            district or "",
                            is_manual=1,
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

                    # 延迟避免请求过于频繁
                    if request_delay > 0:
                        time.sleep(request_delay)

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
