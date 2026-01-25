"""CFDI 数据下载单任务逻辑

负责单个线程下载指定范围的药物或医疗器械临床试验机构备案数据。
"""

import logging
from pathlib import Path
from typing import Dict

from tqdm import tqdm

from common.sqlite import DatabaseConfig, SQLiteClient
from database.institution import (
    get_cfdi_institutions_undownloaded_data_drug,
    get_cfdi_institutions_undownloaded_data_medical_device,
    update_cfdi_institution_is_download,
)
from utils.request import download_and_save_page


def task_drug(
    start_index: int,
    end_index: int,
    thread_id: int,
    database_path: str,
    base_url: str,
    download_path: Path,
    download_config: Dict,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理指定范围的药物机构数据

    每个线程逐个处理数据，下载一个文件后立即更新一行数据。

    Args:
        start_index: 起始索引（从0开始）
        end_index: 结束索引（不包含）
        thread_id: 线程ID
        database_path: 数据库文件路径
        base_url: 基础URL
        download_path: 下载保存路径
        download_config: 下载配置字典
        logger: 日志对象

    Returns:
        dict: 处理结果，包含 {"processed": int, "success": int, "error": int}
    """
    logger.info(f"  线程 {thread_id} 开始处理药物数据: start_index={start_index}, end_index={end_index}")

    download_path_abs = Path(download_path).resolve()

    use_wal_mode = download_config.get("use_wal_mode", True)
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
    )
    thread_db = SQLiteClient(database_path, config)

    thread_pbar = None

    try:
        limit = end_index - start_index
        offset = start_index
        all_institutions = get_cfdi_institutions_undownloaded_data_drug(thread_db, limit=limit, offset=offset)
        total_count = len(all_institutions)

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
            leave=False,
        )

        timeout = download_config.get("timeout", 30.0)
        retry_count = download_config.get("retry_count", 3)
        request_delay = download_config.get("request_delay", 1.0)

        total_processed = 0
        total_success = 0
        total_error = 0

        for registration_number, company_id in all_institutions:
            success = download_and_save_page(
                registration_number,
                company_id,
                base_url,
                download_path_abs,
                thread_db,
                thread_id,
                logger,
                timeout=timeout,
                retry_count=retry_count,
                request_delay=request_delay,
            )

            logger.info(
                f"  线程 {thread_id} 处理完成: registration_number={registration_number}, "
                f"success={success}"
            )

            if success:
                total_success += 1
                try:
                    update_cfdi_institution_is_download(thread_db, registration_number, 1)
                except (ValueError, OSError, RuntimeError) as e:
                    logger.warning(
                        f"  线程 {thread_id} 更新 is_download 失败: "
                        f"registration_number={registration_number}, error={e}"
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
    end_index: int,
    thread_id: int,
    database_path: str,
    base_url: str,
    download_path: Path,
    download_config: Dict,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理指定范围的医疗器械机构数据

    每个线程逐个处理数据，下载一个文件后立即更新一行数据。

    Args:
        start_index: 起始索引（从0开始）
        end_index: 结束索引（不包含）
        thread_id: 线程ID
        database_path: 数据库文件路径
        base_url: 基础URL
        download_path: 下载保存路径
        download_config: 下载配置字典
        logger: 日志对象

    Returns:
        dict: 处理结果，包含 {"processed": int, "success": int, "error": int}
    """
    logger.info(f"  线程 {thread_id} 开始处理医疗器械数据: start_index={start_index}, end_index={end_index}")

    download_path_abs = Path(download_path).resolve()

    use_wal_mode = download_config.get("use_wal_mode", True)
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
    )
    thread_db = SQLiteClient(database_path, config)

    thread_pbar = None

    try:
        limit = end_index - start_index
        offset = start_index
        all_institutions = get_cfdi_institutions_undownloaded_data_medical_device(thread_db, limit=limit, offset=offset)
        total_count = len(all_institutions)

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
            leave=False,
        )

        timeout = download_config.get("timeout", 30.0)
        retry_count = download_config.get("retry_count", 3)
        request_delay = download_config.get("request_delay", 1.0)

        total_processed = 0
        total_success = 0
        total_error = 0

        for registration_number, company_id in all_institutions:
            success = download_and_save_page(
                registration_number,
                company_id,
                base_url,
                download_path_abs,
                thread_db,
                thread_id,
                logger,
                timeout=timeout,
                retry_count=retry_count,
                request_delay=request_delay,
            )

            logger.info(
                f"  线程 {thread_id} 处理完成: registration_number={registration_number}, "
                f"success={success}"
            )

            if success:
                total_success += 1
                try:
                    update_cfdi_institution_is_download(thread_db, registration_number, 1)
                except (ValueError, OSError, RuntimeError) as e:
                    logger.warning(
                        f"  线程 {thread_id} 更新 is_download 失败: "
                        f"registration_number={registration_number}, error={e}"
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
