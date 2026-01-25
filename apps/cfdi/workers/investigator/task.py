"""CFDI 研究者数据同步单任务逻辑

负责从 cfdi_institutions 表读取 registered_specialty_and_principal_investigator 字段，
解析 JSON 数据并同步到 cfdi_investigators 明细表。
"""

import logging
import sqlite3
from contextlib import closing

from tqdm import tqdm

from common.sqlite import DatabaseConfig, SQLiteClient
from database.investigator import get_all_institutions_with_investigators, sync_investigators_from_json


def task(
    database_path: str,
    use_wal_mode: bool,
    logger: logging.Logger,
    busy_timeout_ms: int = 30000,
) -> tuple[int, int]:
    """同步研究者数据到明细表

    从 cfdi_institutions 表读取 registered_specialty_and_principal_investigator 字段，
    解析 JSON 数据并同步到 cfdi_investigators 明细表。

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
            # 查询所有有研究者数据的记录
            rows = get_all_institutions_with_investigators(db)
            total_count = len(rows)

            if total_count == 0:
                logger.info("没有需要处理的研究者数据")
                return 0, 0

            logger.info("研究者数据记录读取完成，总数 = %d", total_count)

            # 创建进度条
            pbar = tqdm(
                total=total_count,
                desc="同步研究者数据",
                unit="条",
                ncols=120,
                position=0,
                leave=True,
            )

            try:
                # 遍历每条记录
                for row in rows:
                    registration_number = row[0]
                    institution_name = row[1] or ""
                    json_data = row[2]

                    try:
                        # 同步数据到明细表
                        count = sync_investigators_from_json(db, registration_number, institution_name, json_data)

                        success_count += 1
                        logger.debug(
                            f"研究者数据同步成功: registration_number={registration_number}, "
                            f"count={count}"
                        )

                    except Exception as e:
                        error_count += 1
                        logger.error(
                            f"研究者数据同步失败: registration_number={registration_number}, error={e}",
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
