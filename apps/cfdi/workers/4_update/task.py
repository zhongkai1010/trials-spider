"""CFDI 数据更新单任务逻辑

负责单个线程下载指定分页范围的药物或医疗器械临床试验机构备案数据。
"""

import logging
from pathlib import Path
from typing import Dict

from tqdm import tqdm

from common.database import DatabaseConfig, SQLiteClient
from database.institution import (
    get_cfdi_institutions_unupdated_data_drug,
    get_cfdi_institutions_unupdated_data_medical_device,
    update_cfdi_institution_is_update,
)
from utils.request import download_and_save_page
from utils.types import UpdateConfig


def task_drug(
    start_index: int,
    limit: int,
    thread_id: int,
    update_config: UpdateConfig,
    database_config: DatabaseConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理指定分页范围的药物机构数据更新

    每个线程根据分页范围查询数据，然后逐个处理，下载一个文件后立即更新一行数据。

    Args:
        start_index: 起始索引（从0开始，用于 offset）
        limit: 每页数量限制
        thread_id: 线程ID
        update_config: 更新配置（base_url、download_path、timeout 等）
        database_config: 数据库配置（database_path 应为已解析路径）
        logger: 日志对象

    Returns:
        dict: 处理结果，包含 {"processed": int, "success": int, "error": int}
    """
    logger.info(f"  线程 {thread_id} 开始处理药物数据更新: start_index={start_index}, limit={limit}")

    download_path_abs = Path(update_config.download_path).resolve()
    thread_db = SQLiteClient(database_config.database_path, database_config)

    thread_pbar = None

    try:
        # 根据分页范围查询数据
        institutions_list = get_cfdi_institutions_unupdated_data_drug(thread_db, limit=limit, offset=start_index)
        total_count = len(institutions_list)

        if total_count == 0:
            return {
                "processed": 0,
                "success": 0,
                "error": 0,
            }

        thread_pbar = tqdm(
            total=total_count,
            desc=f"线程{thread_id}",
            unit="条",
            ncols=120,
            leave=True,
        )

        timeout = update_config.timeout
        total_processed = 0
        total_success = 0
        total_error = 0

        for registration_number, company_id in institutions_list:
            success = download_and_save_page(
                registration_number,
                company_id,
                update_config.base_url,
                download_path_abs,
                thread_db,
                thread_id,
                logger,
                timeout=timeout,
                retry_count=3,
                request_delay=1.0,
            )

            logger.info(f"  线程 {thread_id} 处理完成: registration_number={registration_number}, success={success}")

            if success:
                total_success += 1
                try:
                    update_cfdi_institution_is_update(thread_db, registration_number, 1)
                except (ValueError, OSError, RuntimeError) as e:
                    logger.warning(
                        f"  线程 {thread_id} 更新 is_update 失败: registration_number={registration_number}, error={e}"
                    )
            else:
                total_error += 1

            total_processed += 1

            if thread_pbar:
                thread_pbar.set_description(f"线程{thread_id} {registration_number}")
                thread_pbar.update(1)
                thread_pbar.set_postfix(
                    成功=total_success,
                    失败=total_error,
                )

        return {
            "processed": total_processed,
            "success": total_success,
            "error": total_error,
        }

    finally:
        if thread_pbar:
            thread_pbar.close()
        try:
            thread_db.close()
        except (ValueError, OSError, RuntimeError) as e:
            logger.warning(f"  线程 {thread_id} 关闭数据库连接时发生异常: error={e}")


def task_medical_device(
    start_index: int,
    limit: int,
    thread_id: int,
    update_config: UpdateConfig,
    database_config: DatabaseConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理指定分页范围的医疗器械机构数据更新

    每个线程根据分页范围查询数据，然后逐个处理，下载一个文件后立即更新一行数据。

    Args:
        start_index: 起始索引（从0开始，用于 offset）
        limit: 每页数量限制
        thread_id: 线程ID
        update_config: 更新配置（base_url、download_path、timeout 等）
        database_config: 数据库配置（database_path 应为已解析路径）
        logger: 日志对象

    Returns:
        dict: 处理结果，包含 {"processed": int, "success": int, "error": int}
    """
    logger.info(f"  线程 {thread_id} 开始处理医疗器械数据更新: start_index={start_index}, limit={limit}")

    download_path_abs = Path(update_config.download_path).resolve()
    thread_db = SQLiteClient(database_config.database_path, database_config)

    thread_pbar = None

    try:
        # 根据分页范围查询数据
        institutions_list = get_cfdi_institutions_unupdated_data_medical_device(
            thread_db, limit=limit, offset=start_index
        )
        total_count = len(institutions_list)

        if total_count == 0:
            return {
                "processed": 0,
                "success": 0,
                "error": 0,
            }

        thread_pbar = tqdm(
            total=total_count,
            desc=f"线程{thread_id}",
            unit="条",
            ncols=120,
            leave=True,
        )

        timeout = update_config.timeout
        total_processed = 0
        total_success = 0
        total_error = 0

        for registration_number, company_id in institutions_list:
            success = download_and_save_page(
                registration_number,
                company_id,
                update_config.base_url,
                download_path_abs,
                thread_db,
                thread_id,
                logger,
                timeout=timeout,
                retry_count=3,
                request_delay=1.0,
            )

            logger.info(f"  线程 {thread_id} 处理完成: registration_number={registration_number}, success={success}")

            if success:
                total_success += 1
                try:
                    update_cfdi_institution_is_update(thread_db, registration_number, 1)
                except (ValueError, OSError, RuntimeError) as e:
                    logger.warning(
                        f"  线程 {thread_id} 更新 is_update 失败: registration_number={registration_number}, error={e}"
                    )
            else:
                total_error += 1

            total_processed += 1

            if thread_pbar:
                thread_pbar.set_description(f"线程{thread_id} {registration_number}")
                thread_pbar.update(1)
                thread_pbar.set_postfix(
                    成功=total_success,
                    失败=total_error,
                )

        return {
            "processed": total_processed,
            "success": total_success,
            "error": total_error,
        }

    finally:
        if thread_pbar:
            thread_pbar.close()
        try:
            thread_db.close()
        except (ValueError, OSError, RuntimeError) as e:
            logger.warning(f"  线程 {thread_id} 关闭数据库连接时发生异常: error={e}")
