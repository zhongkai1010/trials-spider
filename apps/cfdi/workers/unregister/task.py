"""CFDI 注销记录检测单任务逻辑

负责检测机构是否已注销：
1. 从数据库获取所有注册号
2. 在指定的最新子文件夹中查找对应的文件
3. 如果文件不存在，则记录到注销记录表
"""

import logging
import sqlite3
from contextlib import closing
from pathlib import Path

from tqdm import tqdm

from common.sqlite import DatabaseConfig, SQLiteClient
from database.cancellation import (
    check_cancellation_exists,
    get_all_registration_numbers,
    get_institution_name_by_registration_number,
    insert_cancellation_record,
)


def task_unregister(
    database_path: str,
    latest_subdir: Path,
    use_wal_mode: bool,
    logger: logging.Logger,
) -> tuple[int, int]:
    """检测并记录注销的机构

    从 cfdi_institutions 表获取所有注册号，在指定的最新子文件夹中查找对应的文件。
    如果文件不存在，则记录到 cfdi_institution_cancellations 表。

    Args:
        database_path: 数据库路径
        latest_subdir: 最新的子目录（用于查找文件）
        use_wal_mode: 是否使用 WAL 模式
        logger: 日志对象

    Returns:
        tuple[int, int]: (成功数量, 失败数量)
    """
    # 创建数据库连接
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
    )

    success_count = 0
    error_count = 0

    try:
        with closing(SQLiteClient(database_path, config)) as db:
            # 查询所有注册号
            registration_numbers = get_all_registration_numbers(db)
            total_count = len(registration_numbers)

            if total_count == 0:
                logger.info("没有需要处理的注册号")
                return 0, 0

            logger.info("注册号读取完成，总数 = %d", total_count)
            logger.info("将在最新子目录中查找文件: %s", latest_subdir)

            # 创建进度条
            pbar = tqdm(
                total=total_count,
                desc="检测注销记录",
                unit="个",
                ncols=120,
                position=0,
                leave=True,
            )

            try:
                # 遍历每个注册号，在最新子目录中查找文件
                for registration_number in registration_numbers:
                    try:
                        # 检查注销记录是否已存在
                        if check_cancellation_exists(db, registration_number):
                            logger.debug(
                                "注销记录已存在，跳过: registration_number=%s",
                                registration_number,
                            )
                            success_count += 1
                            pbar.update(1)
                            continue

                        # 在最新子目录中查找文件（支持多种可能的文件扩展名）
                        file_found = False
                        possible_extensions = ["", ".html", ".htm", ".txt"]

                        for ext in possible_extensions:
                            file_path = latest_subdir / f"{registration_number}{ext}"
                            if file_path.exists() and file_path.is_file():
                                file_found = True
                                break

                        # 如果文件不存在，记录到注销表
                        if not file_found:
                            # 获取机构名称
                            institution_name = get_institution_name_by_registration_number(
                                db, registration_number
                            )

                            # 插入注销记录
                            insert_cancellation_record(
                                db=db,
                                registration_number=registration_number,
                                institution_name=institution_name,
                            )

                            success_count += 1
                            logger.debug(
                                "注销记录已添加: registration_number=%s, institution_name=%s",
                                registration_number,
                                institution_name,
                            )
                        else:
                            # 文件存在，不需要记录注销
                            success_count += 1
                            logger.debug(
                                "文件存在，无需记录注销: registration_number=%s",
                                registration_number,
                            )

                    except Exception as e:
                        error_count += 1
                        logger.error(
                            f"处理注册号失败: registration_number={registration_number}, error={e}",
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
