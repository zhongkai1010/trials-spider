"""CFDI 地理编码单任务逻辑

通过腾讯地图 API 补全省市区信息。
"""

import logging
import sqlite3
import time
from contextlib import closing

from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.cfdi_institutions import update_institution_province_city_district
from utils.geocoder import call_geocoder_api, extract_address_components
from utils.types import GeocoderConfig


def task(
    geocoder_config: GeocoderConfig,
    logger: logging.Logger,
    rows: list[dict],
) -> tuple[int, int]:
    """通过腾讯地图 API 补全 province、city 或 district 为空字符串的记录的省市区信息

    对 run 已查询出的记录逐条调用腾讯地图 API 解析地址，并更新省市区信息到数据库。

    Args:
        geocoder_config: 地理编码配置（request_delay、数据库等）
        logger: 日志对象
        rows: 待处理记录列表（含 registration_number、address），与 get_institutions_without_city_or_district 一致

    Returns:
        tuple[int, int]: (成功数量, 失败数量)
    """
    request_delay = geocoder_config.request_delay

    success_count = 0
    error_count = 0

    total_count = len(rows)
    if total_count == 0:
        return 0, 0

    try:
        with closing(SQLiteClient(geocoder_config.database_path, geocoder_config)) as db:

            # 创建进度条（勿使用 tqdm[...] 下标写法, 在部分 Python/tqdm 版本会报 not subscriptable）
            pbar = create_tqdm(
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
                        result = call_geocoder_api(address, logger)
                        if not result:
                            error_count += 1
                            # 使用 warning 而非 debug, 以便默认 INFO 级别文件日志能定位失败备案号与地址
                            logger.warning(
                                "  地理编码 API 无可用结果: registration_number=%s, address=%s",
                                registration_number,
                                address,
                            )
                            pbar.update(1)
                            if request_delay > 0:
                                time.sleep(request_delay)
                            continue

                        # 提取省市区信息
                        province, city, district = extract_address_components(result)

                        # 如果提取失败，记录错误
                        if not province and not city and not district:
                            error_count += 1
                            logger.warning(
                                "  地理编码结果中无省市区: registration_number=%s, address=%s",
                                registration_number,
                                address,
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
                            "  地址补全异常: registration_number=%s, address=%s, error=%s",
                            registration_number,
                            address,
                            e,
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
