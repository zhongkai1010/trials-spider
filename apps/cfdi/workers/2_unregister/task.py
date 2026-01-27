"""CFDI 注销记录检测单任务逻辑

接收 API 已汇总的备案号集合，与 cfdi_institutions 中的记录对比，
若不在集合中则将该记录标记为已删除（is_deleted=1）。
"""

import logging
import sqlite3
from contextlib import closing
from typing import Set

from common.sqlite import DatabaseConfig, SQLiteClient
from database.institution import get_all_registration_numbers, mark_institutions_deleted_by_registration_numbers


def task(
    database_path: str,
    use_wal_mode: bool,
    api_registration_numbers: Set[str],
    logger: logging.Logger,
    busy_timeout_ms: int = 30000,
) -> tuple[int, int]:
    """检测并标记已注销的机构

    1. 从 cfdi_institutions 取出所有 registration_number
    2. 将不在 api_registration_numbers 中的记录标记为 is_deleted=1

    Args:
        database_path: 数据库路径
        use_wal_mode: 是否使用 WAL 模式
        api_registration_numbers: API 端全部备案号集合（由 run 提前请求药物、医疗器械接口汇总）
        logger: 日志对象

    Returns:
        tuple[int, int]: (标记删除数量, 失败数量)
    """
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
        busy_timeout_ms=busy_timeout_ms,
    )
    marked_count = 0

    try:
        with closing(SQLiteClient(database_path, config)) as db:
            db_list = get_all_registration_numbers(db)
            to_mark = [r for r in db_list if r not in api_registration_numbers]

            if not to_mark:
                logger.info("没有需要标记删除的记录")
                return 0, 0

            logger.info("数据库备案号总数: %d，不在 API 中需标记删除: %d", len(db_list), len(to_mark))
            marked_count = mark_institutions_deleted_by_registration_numbers(db, to_mark)
            logger.info("已标记删除: %d 条", marked_count)
            return marked_count, 0

    except sqlite3.Error as e:
        logger.error("数据库操作失败: %s", e, exc_info=True)
        raise
    except KeyboardInterrupt:
        logger.warning("\n" + "=" * 60)
        logger.warning("收到中断信号（Ctrl+C）")
        logger.warning("=" * 60)
        raise
