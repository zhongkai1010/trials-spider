"""CFDI 省份补全单任务逻辑

通过拼接地址补全省份信息。处理本区间内记录。
"""

import logging
from contextlib import closing
from typing import List

from common.address_region import parse_address_with_region_json
from common.address_types import RegionJson
from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.cfdi_institutions import update_institution_province_city_district
from utils.types import ProvinceConfig


def task(
    slice: List[dict],
    province_config: ProvinceConfig,
    region_data: RegionJson,
    logger: logging.Logger,
    thread_id: int,
) -> tuple[int, int]:
    """处理指定区间内的省份补全记录（单个线程的执行逻辑，由 run.py 的线程池调用）

    本线程内创建独立进度条，不入参。

    Args:
        slice: 本区间记录列表，每项为 dict，含 registration_number, institution_name, address, other_address
        province_config: 省份补全配置（含数据库等）
        region_data: 区域基础 JSON 数据（用于 parse_address_with_region_json）
        logger: 日志对象
        thread_id: 线程编号

    Returns:
        tuple[int, int]: (成功数量, 失败数量)
    """
    success_count = 0
    error_count = 0
    thread_pbar = create_tqdm(
        total=len(slice),
        desc=f"线程{thread_id}",
        unit="条",
        ncols=120,
        position=thread_id - 1,
        leave=True,
    )
    try:
        with closing(SQLiteClient(province_config.database_path, province_config)) as db:
            for row in slice:
                try:
                    registration_number = row["registration_number"]
                    institution_name = row.get("institution_name") or ""
                    address = row.get("address") or ""
                    other_address = row.get("other_address") or ""

                    province: str | None = None
                    city: str | None = None
                    district: str | None = None

                    # 优先用「机构名 + other_address」解析, 有省名则采用该结果
                    if other_address and other_address.strip():
                        combined_other = f"{institution_name}{other_address}".strip()
                        if combined_other:
                            p_o, c_o, d_o = parse_address_with_region_json(combined_other, region_data)
                            if p_o and p_o.strip():
                                province, city, district = p_o, c_o, d_o
                                logger.debug(
                                    "  使用 other_address 解析成功: "
                                    "registration_number=%s, province=%s, city=%s, district=%s",
                                    registration_number,
                                    p_o,
                                    c_o,
                                    d_o,
                                )

                    # 仍无有效省名时, 再用「机构名 + address」解析
                    if not province or not province.strip():
                        combined_main = f"{institution_name}{address}".strip()
                        if not combined_main:
                            logger.warning("  拼接地址为空: registration_number=%s", registration_number)
                            raise ValueError("拼接地址为空")

                        p_a, c_a, d_a = parse_address_with_region_json(combined_main, region_data)
                        # 仅当本路径解析出省名时才覆盖, 市区保留已有非空值
                        if p_a and p_a.strip():
                            province = p_a
                            city = c_a if (c_a and c_a.strip()) else city
                            district = d_a if (d_a and d_a.strip()) else district
                            logger.debug(
                                "  使用 address 解析成功: "
                                "registration_number=%s, province=%s, city=%s, district=%s",
                                registration_number,
                                p_a,
                                c_a,
                                d_a,
                            )

                    update_institution_province_city_district(
                        db,
                        registration_number,
                        province or "",
                        city or "",
                        district or "",
                    )
                    logger.debug(
                        "  地址补全成功: registration_number=%s, province=%s, city=%s, district=%s",
                        registration_number,
                        province,
                        city,
                        district,
                    )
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
