"""CFDI 地址解析单任务逻辑

负责从数据库读取所有记录，解析地址字段并更新省市区信息。
"""

import logging
import sqlite3
from contextlib import closing

from tqdm import tqdm

from common.sqlite import DatabaseConfig, SQLiteClient
from database.institution import (
    get_all_institutions_with_address,
    update_institution_province_city_district,
)
from utils.address import parse_address


def task(
    database_path: str,
    use_wal_mode: bool,
    logger: logging.Logger,
    busy_timeout_ms: int = 30000,
) -> tuple[int, int]:
    """解析所有记录的地址字段并更新省市区信息

    Args:
        database_path: 数据库路径
        use_wal_mode: 是否使用 WAL 模式
        logger: 日志对象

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
            # 查询所有记录的 registration_number 和 address
            rows = get_all_institutions_with_address(db)
            total_count = len(rows)

            if total_count == 0:
                logger.info("没有需要处理的地址记录")
                return 0, 0

            logger.info("地址记录读取完成，总数 = %d", total_count)

            # 创建进度条
            pbar = tqdm(
                total=total_count,
                desc="解析地址",
                unit="条",
                ncols=120,
                position=0,
                leave=True,
            )

            try:
                # 遍历每条记录
                for row in rows:
                    registration_number = row["registration_number"]
                    address = row["address"]

                    try:
                        # 解析地址
                        province, city, district = parse_address(address)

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
                            f"地址解析成功: registration_number={registration_number}, "
                            f"province={province}, city={city}, district={district}"
                        )

                    except Exception as e:
                        error_count += 1
                        logger.error(
                            f"地址解析失败: registration_number={registration_number}, error={e}",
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
