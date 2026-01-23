"""CFDI 数据下载单任务逻辑

负责下载药物或医疗器械临床试验机构备案数据。
"""

import logging
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from database.institution import (
    batch_update_cfdi_institutions_is_download,
    get_cfdi_institutions_undownloaded_count_drug,
    get_cfdi_institutions_undownloaded_count_medical_device,
    get_cfdi_institutions_undownloaded_data_drug,
    get_cfdi_institutions_undownloaded_data_medical_device,
    update_cfdi_institution_is_download,
)
from tqdm import tqdm

from common.sqlite import DatabaseConfig, SQLiteClient
from common.thread import split_tasks
from utils.net import download_and_save_page

# 结果字典键名常量
RESULT_KEY_THREAD_ID = "thread_id"
RESULT_KEY_START_INDEX = "start_index"
RESULT_KEY_END_INDEX = "end_index"
RESULT_KEY_TOTAL_PROCESSED = "total_processed"
RESULT_KEY_SUCCESS_COUNT = "success_count"
RESULT_KEY_ERROR_COUNT = "error_count"
RESULT_KEY_STATUS = "status"

# 结果状态常量
RESULT_STATUS_COMPLETED = "completed"
RESULT_STATUS_FAILED = "failed"


def _process_institutions_range_drug(
    start_index: int,
    end_index: int,
    thread_id: int,
    database_path: str,
    base_url: str,
    download_path: Path,
    download_config: Dict,
    logger: logging.Logger,
    institutions_pbar: Optional[Any] = None,
) -> Dict:
    """处理指定范围的药物机构数据

    每个线程按分页处理数据，下载页面并保存。

    Args:
        start_index: 起始索引（从0开始）
        end_index: 结束索引（不包含）
        thread_id: 线程ID
        database_path: 数据库文件路径
        base_url: 基础URL
        download_path: 下载保存路径
        download_config: 下载配置字典
        logger: 日志对象
        institutions_pbar: 进度条对象（可选），用于更新下载进度

    Returns:
        dict: 处理结果
    """
    # 步骤1: 记录线程开始处理的日志
    logger.info(
        f"线程 {thread_id} 开始处理药物数据: start_index={start_index}, end_index={end_index}"
    )

    # 步骤2: 转换为绝对路径（目录已在 main.py 中创建）
    download_path_abs = Path(download_path).resolve()

    # 步骤3: 在线程中创建独立的数据库连接（整个线程生命周期内复用）
    use_wal_mode = download_config.get("use_wal_mode", True)
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
    )
    thread_db = SQLiteClient(database_path, config)

    try:
        # 步骤4: 从数据库获取该索引范围内的未下载数据（药物）
        limit = end_index - start_index
        offset = start_index
        all_institutions = get_cfdi_institutions_undownloaded_data_drug(
            thread_db, limit=limit, offset=offset
        )
        total_count = len(all_institutions)

        # 步骤5: 如果没有数据，直接返回空结果
        if total_count == 0:
            return {
                RESULT_KEY_THREAD_ID: thread_id,
                RESULT_KEY_START_INDEX: start_index,
                RESULT_KEY_END_INDEX: end_index,
                RESULT_KEY_TOTAL_PROCESSED: 0,
                RESULT_KEY_SUCCESS_COUNT: 0,
                RESULT_KEY_ERROR_COUNT: 0,
                RESULT_KEY_STATUS: RESULT_STATUS_COMPLETED,
            }

        # 步骤6: 从配置中获取下载配置
        page_size = download_config.get("page_size", 10)  # 分页大小（每批处理的记录数）
        use_batch = download_config.get("db_batch_enabled", True)  # 是否启用批量操作
        timeout = download_config.get("timeout", 30.0)  # 请求超时时间
        retry_count = download_config.get("retry_count", 3)  # 重试次数
        request_delay = download_config.get("request_delay", 1.0)  # 请求间隔

        # 步骤7: 初始化统计变量
        total_processed = 0
        total_success = 0
        total_error = 0

        # 步骤8: 按分页循环处理数据（每批处理 page_size 条记录）
        for page_start in range(0, total_count, page_size):
            # 步骤9: 计算当前批次的结束位置（确保不超过总数据量）
            page_end = min(page_start + page_size, total_count)
            # 步骤10: 获取当前批次的数据切片
            page_institutions = all_institutions[page_start:page_end]

            success_count = 0
            error_count = 0
            success_reg_numbers: List[str] = []

            for registration_number, company_id in page_institutions:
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
                    f"线程 {thread_id} 处理完成: registration_number={registration_number}, "
                    f"company_id={company_id}, success={success}"
                )

                if success:
                    success_count += 1
                    if use_batch:
                        success_reg_numbers.append(registration_number)
                    else:
                        try:
                            update_cfdi_institution_is_download(
                                thread_db, registration_number, 1
                            )
                        except (ValueError, OSError, RuntimeError) as e:
                            logger.warning(
                                f"线程 {thread_id} 更新 is_download 失败: "
                                f"registration_number={registration_number}, error={e}"
                            )
                else:
                    error_count += 1

                if institutions_pbar:
                    institutions_pbar.update(1)
                    institutions_pbar.set_postfix(
                        成功=total_success + success_count,
                        失败=total_error + error_count,
                    )

            if use_batch and success_reg_numbers:
                try:
                    updated = batch_update_cfdi_institutions_is_download(
                        thread_db, success_reg_numbers, is_download=1
                    )
                    logger.info(
                        f"线程 {thread_id} 批量更新 is_download 成功: updated={updated}"
                    )
                except (ValueError, OSError, RuntimeError) as e:
                    logger.warning(
                        f"线程 {thread_id} 批量更新失败，回退到逐条更新: error={e}"
                    )
                    for reg_num in success_reg_numbers:
                        try:
                            update_cfdi_institution_is_download(thread_db, reg_num, 1)
                        except (ValueError, OSError, RuntimeError):
                            pass

            total_success += success_count
            total_error += error_count
            total_processed += success_count + error_count

        # 步骤11: 构建并返回处理结果字典
        return {
            RESULT_KEY_THREAD_ID: thread_id,
            RESULT_KEY_START_INDEX: start_index,
            RESULT_KEY_END_INDEX: end_index,
            RESULT_KEY_TOTAL_PROCESSED: total_processed,
            RESULT_KEY_SUCCESS_COUNT: total_success,
            RESULT_KEY_ERROR_COUNT: total_error,
            RESULT_KEY_STATUS: RESULT_STATUS_COMPLETED,
        }

    finally:
        try:
            thread_db.close()
        except (ValueError, OSError, RuntimeError) as e:
            logger.warning(f"线程 {thread_id} 关闭数据库连接时发生异常: error={e}")


def _process_institutions_range_medical_device(
    start_index: int,
    end_index: int,
    thread_id: int,
    database_path: str,
    base_url: str,
    download_path: Path,
    download_config: Dict,
    logger: logging.Logger,
    institutions_pbar: Optional[Any] = None,
) -> Dict:
    """处理指定范围的医疗器械机构数据

    每个线程按分页处理数据，下载页面并保存。

    Args:
        start_index: 起始索引（从0开始）
        end_index: 结束索引（不包含）
        thread_id: 线程ID
        database_path: 数据库文件路径
        base_url: 基础URL
        download_path: 下载保存路径
        download_config: 下载配置字典
        logger: 日志对象
        institutions_pbar: 进度条对象（可选），用于更新下载进度

    Returns:
        dict: 处理结果
    """
    # 步骤1: 记录线程开始处理的日志
    logger.info(
        f"线程 {thread_id} 开始处理医疗器械数据: start_index={start_index}, end_index={end_index}"
    )

    # 步骤2: 转换为绝对路径（目录已在 main.py 中创建）
    download_path_abs = Path(download_path).resolve()

    # 步骤3: 在线程中创建独立的数据库连接（整个线程生命周期内复用）
    use_wal_mode = download_config.get("use_wal_mode", True)
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
    )
    thread_db = SQLiteClient(database_path, config)

    try:
        # 步骤4: 从数据库获取该索引范围内的未下载数据（医疗器械）
        limit = end_index - start_index
        offset = start_index
        all_institutions = get_cfdi_institutions_undownloaded_data_medical_device(
            thread_db, limit=limit, offset=offset
        )
        total_count = len(all_institutions)

        # 步骤5: 如果没有数据，直接返回空结果
        if total_count == 0:
            return {
                RESULT_KEY_THREAD_ID: thread_id,
                RESULT_KEY_START_INDEX: start_index,
                RESULT_KEY_END_INDEX: end_index,
                RESULT_KEY_TOTAL_PROCESSED: 0,
                RESULT_KEY_SUCCESS_COUNT: 0,
                RESULT_KEY_ERROR_COUNT: 0,
                RESULT_KEY_STATUS: RESULT_STATUS_COMPLETED,
            }

        # 步骤6: 从配置中获取下载配置
        page_size = download_config.get("page_size", 10)  # 分页大小（每批处理的记录数）
        use_batch = download_config.get("db_batch_enabled", True)  # 是否启用批量操作
        timeout = download_config.get("timeout", 30.0)  # 请求超时时间
        retry_count = download_config.get("retry_count", 3)  # 重试次数
        request_delay = download_config.get("request_delay", 1.0)  # 请求间隔

        # 步骤7: 初始化统计变量
        total_processed = 0
        total_success = 0
        total_error = 0

        # 步骤8: 按分页循环处理数据（每批处理 page_size 条记录）
        for page_start in range(0, total_count, page_size):
            # 步骤9: 计算当前批次的结束位置（确保不超过总数据量）
            page_end = min(page_start + page_size, total_count)
            # 步骤10: 获取当前批次的数据切片
            page_institutions = all_institutions[page_start:page_end]

            success_count = 0
            error_count = 0
            success_reg_numbers: List[str] = []

            for registration_number, company_id in page_institutions:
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
                    f"线程 {thread_id} 处理完成: registration_number={registration_number}, "
                    f"company_id={company_id}, success={success}"
                )

                if success:
                    success_count += 1
                    if use_batch:
                        success_reg_numbers.append(registration_number)
                    else:
                        try:
                            update_cfdi_institution_is_download(
                                thread_db, registration_number, 1
                            )
                        except (ValueError, OSError, RuntimeError) as e:
                            logger.warning(
                                f"线程 {thread_id} 更新 is_download 失败: "
                                f"registration_number={registration_number}, error={e}"
                            )
                else:
                    error_count += 1

                if institutions_pbar:
                    institutions_pbar.update(1)
                    institutions_pbar.set_postfix(
                        成功=total_success + success_count,
                        失败=total_error + error_count,
                    )

            if use_batch and success_reg_numbers:
                try:
                    updated = batch_update_cfdi_institutions_is_download(
                        thread_db, success_reg_numbers, is_download=1
                    )
                    logger.info(
                        f"线程 {thread_id} 批量更新 is_download 成功: updated={updated}"
                    )
                except (ValueError, OSError, RuntimeError) as e:
                    logger.warning(
                        f"线程 {thread_id} 批量更新失败，回退到逐条更新: error={e}"
                    )
                    for reg_num in success_reg_numbers:
                        try:
                            update_cfdi_institution_is_download(thread_db, reg_num, 1)
                        except (ValueError, OSError, RuntimeError):
                            pass

            total_success += success_count
            total_error += error_count
            total_processed += success_count + error_count

        # 步骤11: 构建并返回处理结果字典
        return {
            RESULT_KEY_THREAD_ID: thread_id,
            RESULT_KEY_START_INDEX: start_index,
            RESULT_KEY_END_INDEX: end_index,
            RESULT_KEY_TOTAL_PROCESSED: total_processed,
            RESULT_KEY_SUCCESS_COUNT: total_success,
            RESULT_KEY_ERROR_COUNT: total_error,
            RESULT_KEY_STATUS: RESULT_STATUS_COMPLETED,
        }

    finally:
        try:
            thread_db.close()
        except (ValueError, OSError, RuntimeError) as e:
            logger.warning(f"线程 {thread_id} 关闭数据库连接时发生异常: error={e}")


def task_drug(
    download_config: Dict[str, Any],
    database_path: str,
    base_url: str,
    download_path: Path,
    max_workers: int,
    logger: logging.Logger,
) -> Tuple[int, int]:
    """下载药物临床试验机构备案数据

    Args:
        download_config: 下载配置字典
        database_path: 数据库路径
        base_url: 基础URL
        download_path: 下载保存路径
        max_workers: 最大工作线程数
        logger: 日志对象

    Returns:
        Tuple[int, int]: (成功数量, 失败数量)
    """
    # 创建数据库连接获取总数
    use_wal_mode = download_config.get("use_wal_mode", True)
    config_db = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
    )

    with closing(SQLiteClient(database_path, config_db)) as db:
        total_count = get_cfdi_institutions_undownloaded_count_drug(db)

    if total_count == 0:
        logger.info("没有需要下载的药物数据")
        return 0, 0

    logger.info("药物数据总数 = %d", total_count)

    # 分配任务
    tasks = split_tasks(total_count, max_workers, start_index=0)
    logger.info("任务分配，总数 = %d，任务数 = %d", total_count, len(tasks))

    # 构建线程参数
    thread_args = [
        (
            start,
            end + 1,
            i + 1,
            database_path,
            base_url,
            download_path,
            download_config,
            logger,
            None,
        )
        for i, (start, end) in enumerate(tasks)
    ]

    # 创建进度条
    institutions_pbar = tqdm(
        total=total_count, desc="药物数据下载", unit="条", ncols=120
    )

    # 更新 thread_args，添加进度条
    thread_args_with_pbar = [
        (
            start,
            end + 1,
            thread_id,
            database_path,
            base_url,
            download_path,
            download_config,
            logger,
            institutions_pbar,
        )
        for start, end, thread_id, _, _, _, _, _, _ in thread_args
    ]

    results: List[Dict] = []
    try:
        from concurrent.futures import ThreadPoolExecutor, as_completed

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [
                executor.submit(_process_institutions_range_drug, *task_args)
                for task_args in thread_args_with_pbar
            ]

            # 等待所有线程完成
            for future in as_completed(futures):
                try:
                    result = future.result()
                    results.append(result)
                except (ValueError, OSError, RuntimeError) as e:
                    logger.error("线程执行异常: %s", e)
                except Exception as e:
                    logger.error("线程执行发生未知异常: %s", e, exc_info=True)

    except KeyboardInterrupt:
        logger.warning("\n" + "=" * 60)
        logger.warning("收到中断信号（Ctrl+C）")
        logger.warning("=" * 60)
        raise
    finally:
        institutions_pbar.close()

    # 汇总统计结果
    total_success = sum(
        r.get(RESULT_KEY_SUCCESS_COUNT, 0) for r in results if isinstance(r, dict)
    )
    total_error = sum(
        r.get(RESULT_KEY_ERROR_COUNT, 0) for r in results if isinstance(r, dict)
    )

    return total_success, total_error


def task_medical_device(
    download_config: Dict[str, Any],
    database_path: str,
    base_url: str,
    download_path: Path,
    max_workers: int,
    logger: logging.Logger,
) -> Tuple[int, int]:
    """下载医疗器械临床试验机构备案数据

    Args:
        download_config: 下载配置字典
        database_path: 数据库路径
        base_url: 基础URL
        download_path: 下载保存路径
        max_workers: 最大工作线程数
        logger: 日志对象

    Returns:
        Tuple[int, int]: (成功数量, 失败数量)
    """
    # 创建数据库连接获取总数
    use_wal_mode = download_config.get("use_wal_mode", True)
    config_db = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
    )

    with closing(SQLiteClient(database_path, config_db)) as db:
        total_count = get_cfdi_institutions_undownloaded_count_medical_device(db)

    if total_count == 0:
        logger.info("没有需要下载的医疗器械数据")
        return 0, 0

    logger.info("医疗器械数据总数 = %d", total_count)

    # 分配任务
    tasks = split_tasks(total_count, max_workers, start_index=0)
    logger.info("任务分配，总数 = %d，任务数 = %d", total_count, len(tasks))

    # 构建线程参数
    thread_args = [
        (
            start,
            end + 1,
            i + 1,
            database_path,
            base_url,
            download_path,
            download_config,
            logger,
            None,
        )
        for i, (start, end) in enumerate(tasks)
    ]

    # 创建进度条
    institutions_pbar = tqdm(
        total=total_count, desc="医疗器械数据下载", unit="条", ncols=120
    )

    # 更新 thread_args，添加进度条
    thread_args_with_pbar = [
        (
            start,
            end + 1,
            thread_id,
            database_path,
            base_url,
            download_path,
            download_config,
            logger,
            institutions_pbar,
        )
        for start, end, thread_id, _, _, _, _, _, _ in thread_args
    ]

    results: List[Dict] = []
    try:
        from concurrent.futures import ThreadPoolExecutor, as_completed

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [
                executor.submit(_process_institutions_range_medical_device, *task_args)
                for task_args in thread_args_with_pbar
            ]

            # 等待所有线程完成
            for future in as_completed(futures):
                try:
                    result = future.result()
                    results.append(result)
                except (ValueError, OSError, RuntimeError) as e:
                    logger.error("线程执行异常: %s", e)
                except Exception as e:
                    logger.error("线程执行发生未知异常: %s", e, exc_info=True)

    except KeyboardInterrupt:
        logger.warning("\n" + "=" * 60)
        logger.warning("收到中断信号（Ctrl+C）")
        logger.warning("=" * 60)
        raise
    finally:
        institutions_pbar.close()

    # 汇总统计结果
    total_success = sum(
        r.get(RESULT_KEY_SUCCESS_COUNT, 0) for r in results if isinstance(r, dict)
    )
    total_error = sum(
        r.get(RESULT_KEY_ERROR_COUNT, 0) for r in results if isinstance(r, dict)
    )

    return total_success, total_error
