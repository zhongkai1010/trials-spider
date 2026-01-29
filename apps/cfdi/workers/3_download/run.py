"""CFDI 数据下载 run 模块

提供 run 入口及 ThreadPoolExecutor 并发逻辑：
1. 加载配置和初始化
2. 数据库初始化
3. 根据最大下载数查询需要下载的数据（按 registration_number 升序排序）
4. 任务分配
5. 并发执行下载任务
6. 结果汇总和统计
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, List, Tuple

from common.log import remove_console_handlers, restore_handlers_from_config
from common.sqlite import DatabaseConfig, SQLiteClient
from common.thread import split_tasks
from constants import APP_NAME
from database.db import initialize_database_and_table
from database.institution import (
    get_cfdi_institutions_undownloaded_count_drug,
    get_cfdi_institutions_undownloaded_count_medical_device,
)
from utils.config import load_download_config

from .task import task_drug, task_medical_device


def _run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 数据下载主流程

    执行流程：
    1. 加载配置和初始化
    2. 数据库初始化（如果 init_database=True）
    3. 执行药物数据下载（按 registration_number 升序排序，限制最大下载数）
    4. 执行医疗器械数据下载（按 registration_number 升序排序，限制最大下载数）
    5. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    download_config = load_download_config(config, config_path)

    # 记录配置信息
    logger.info("  任务名称: %s", download_config.get("name", "数据下载"))
    logger.info("  基础URL: %s", download_config.get("base_url", ""))
    logger.info("  线程数: %d", download_config.get("thread_count", 10))
    logger.info("  最大下载数: %d", download_config.get("max_download_count", 500))
    logger.info("  下载路径: %s", download_config.get("download_path", ""))
    logger.info("  超时时间: %.1f 秒", download_config.get("timeout", 30.0))
    logger.info("  数据库路径: %s", download_config.get("database_path", ""))
    logger.info("  WAL模式: %s", download_config.get("use_wal_mode", True))

    database_path = download_config.get("database_path")
    create_if_not_exists = config.getboolean("database", "create_if_not_exists", fallback=True)
    use_wal_mode = download_config.get("use_wal_mode", True)

    if not database_path or not str(database_path).strip():
        logger.error("  数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # 步骤2: 数据库初始化（如果需要）
    logger.info("步骤2: 数据库初始化")
    if init_database:
        try:
            database_path_str = initialize_database_and_table(
                logger=logger,
                database_path=Path(database_path),
                create_if_not_exists=create_if_not_exists,
                use_wal_mode=use_wal_mode,
                busy_timeout_ms=download_config.get("busy_timeout_ms", 30000),
            )
            logger.info("  数据库初始化成功，路径=%s", database_path_str)
        except RuntimeError as exc:
            logger.error("  数据库初始化失败: %s", str(exc))
            return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    else:
        database_path_str = str(database_path)
        logger.info("  数据库初始化，已跳过")
    logger.info("-" * 60)

    # 步骤3: 确保下载目录存在
    logger.info("步骤3: 准备下载目录")

    download_path = download_config.get("download_path")
    if not download_path or not str(download_path).strip():
        logger.error("  下载路径未配置")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    try:
        download_path.mkdir(parents=True, exist_ok=True)
        logger.info("  下载目录准备完成，路径=%s", download_path)
    except (ValueError, OSError, RuntimeError) as e:
        logger.error("  下载目录创建失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # 步骤4: 执行药物数据下载
    logger.info("步骤4: 执行药物数据下载")

    # 步骤4.1: 获取药物数据总数
    use_wal_mode = download_config.get("use_wal_mode", True)
    max_download_count = download_config.get("max_download_count", 500)
    config_db = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=False,
        busy_timeout_ms=download_config.get("busy_timeout_ms", 30000),
    )

    with closing(SQLiteClient(database_path_str, config_db)) as db:
        drug_total_count = get_cfdi_institutions_undownloaded_count_drug(db)
        # 限制最大下载数
        drug_total_count = min(drug_total_count, max_download_count)

    if drug_total_count == 0:
        logger.info("  没有需要下载的药物数据")
        drug_success = 0
        drug_error = 0
    else:
        logger.info("  药物数据总数: %d（最大下载数: %d）", drug_total_count, max_download_count)

        # 步骤4.2: 任务分配（使用 split_tasks 计算分页范围）
        thread_count = download_config.get("thread_count", 10)
        task_ranges = split_tasks(drug_total_count, thread_count, start_index=0)

        logger.info("  线程数: %d", thread_count)
        logger.info("  任务数: %d", len(task_ranges))
        logger.info("  任务分配:")
        for i, (start, end) in enumerate(task_ranges, 1):
            logger.info("    任务 %d: start_index=%d, end_index=%d", i, start, end)

        # 步骤4.3: 构建线程参数
        base_url = download_config.get("base_url", "")
        task_args: List[Tuple] = [
            (
                start,
                end - start + 1,  # end_index 是闭区间，limit = end - start + 1
                i + 1,
                database_path_str,
                base_url,
                download_path,
                download_config,
                logger,
            )
            for i, (start, end) in enumerate(task_ranges)
        ]

        # 步骤4.4: 并发执行下载任务
        logger.info("-" * 60)

        executor = None
        drug_results: List[Dict[str, int]] = []
        drug_success = 0
        drug_error = 0

        try:
            executor = ThreadPoolExecutor(max_workers=thread_count)
            future_to_args = {executor.submit(task_drug, *args): args for args in task_args}
            logger.info("  开始执行药物数据下载任务...")
            logger.info("  启动 %d 个并发任务", len(future_to_args))
            # 在任务分配完成后，移除控制台处理器，避免干扰进度条显示
            remove_console_handlers(logger)

            for future in as_completed(future_to_args):
                try:
                    result = future.result()
                    drug_results.append(result)
                    success = result.get("success", 0)
                    error = result.get("error", 0)
                    drug_success += success
                    drug_error += error
                    logger.info(
                        "  任务执行完成: 成功=%d, 失败=%d",
                        success,
                        error,
                    )
                except Exception as e:
                    logger.error("  任务异常: %s", e, exc_info=True)
        except KeyboardInterrupt:
            logger.warning("  收到用户中断（Ctrl+C）")
            if executor:
                executor.shutdown(wait=False)
            raise SystemExit("用户中断下载任务")
        except SystemExit:
            logger.warning("  收到系统退出信号")
            if executor:
                executor.shutdown(wait=False)
            raise
        except Exception as e:
            logger.error("  药物数据下载异常: %s", e, exc_info=True)
            if executor:
                executor.shutdown(wait=False)
            raise
        finally:
            # 恢复控制台 / 文件 handler 时，继续使用 download 节点里的 log_filename
            worker_log_filename = config.get("download", "log_filename", fallback=None)
            if worker_log_filename is not None:
                worker_log_filename = worker_log_filename.strip() or None
            restore_handlers_from_config(
                logger,
                config,
                clear_all=False,
                log_filename_override=worker_log_filename,
            )
            if executor:
                executor.shutdown(wait=True)

        logger.info("  药物数据下载完成，成功=%d，失败=%d", drug_success, drug_error)

    logger.info("-" * 60)

    # 步骤5: 执行医疗器械数据下载
    logger.info("步骤5: 执行医疗器械数据下载")

    # 步骤5.1: 获取医疗器械数据总数
    with closing(SQLiteClient(database_path_str, config_db)) as db:
        medical_total_count = get_cfdi_institutions_undownloaded_count_medical_device(db)
        # 限制最大下载数
        medical_total_count = min(medical_total_count, max_download_count)

    if medical_total_count == 0:
        logger.info("  没有需要下载的医疗器械数据")
        medical_success = 0
        medical_error = 0
    else:
        logger.info("  医疗器械数据总数: %d（最大下载数: %d）", medical_total_count, max_download_count)

        # 步骤5.2: 任务分配（使用 split_tasks 计算分页范围）
        thread_count = download_config.get("thread_count", 10)
        task_ranges = split_tasks(medical_total_count, thread_count, start_index=0)

        logger.info("  线程数: %d", thread_count)
        logger.info("  任务数: %d", len(task_ranges))
        logger.info("  任务分配:")
        for i, (start, end) in enumerate(task_ranges, 1):
            logger.info("    任务 %d: start_index=%d, end_index=%d", i, start, end)

        # 步骤5.3: 构建线程参数
        task_args = [
            (
                start,
                end - start + 1,  # end_index 是闭区间，limit = end - start + 1
                i + 1,
                database_path_str,
                base_url,
                download_path,
                download_config,
                logger,
            )
            for i, (start, end) in enumerate(task_ranges)
        ]

        # 步骤5.4: 并发执行下载任务
        logger.info("-" * 60)
        remove_console_handlers(logger)
        executor = None
        medical_results: List[Dict[str, int]] = []
        medical_success = 0
        medical_error = 0

        try:
            executor = ThreadPoolExecutor(max_workers=thread_count)
            future_to_args = {executor.submit(task_medical_device, *args): args for args in task_args}
            logger.info("  开始执行医疗器械数据下载任务...")
            logger.info("  启动 %d 个并发任务", len(future_to_args))

            for future in as_completed(future_to_args):
                try:
                    result = future.result()
                    medical_results.append(result)
                    success = result.get("success", 0)
                    error = result.get("error", 0)
                    medical_success += success
                    medical_error += error
                    logger.info(
                        "  任务执行完成: 成功=%d, 失败=%d",
                        success,
                        error,
                    )
                except Exception as e:
                    logger.error("  任务异常: %s", e, exc_info=True)
        except KeyboardInterrupt:
            logger.warning("  收到用户中断（Ctrl+C）")
            if executor:
                executor.shutdown(wait=False)
            raise SystemExit("用户中断下载任务")
        except SystemExit:
            logger.warning("  收到系统退出信号")
            if executor:
                executor.shutdown(wait=False)
            raise
        except Exception as e:
            logger.error("  医疗器械数据下载异常: %s", e, exc_info=True)
            if executor:
                executor.shutdown(wait=False)
            raise
        finally:
            # 恢复控制台 / 文件 handler 时，继续使用 download 节点里的 log_filename
            worker_log_filename = config.get("download", "log_filename", fallback=None)
            if worker_log_filename is not None:
                worker_log_filename = worker_log_filename.strip() or None
            restore_handlers_from_config(
                logger,
                config,
                clear_all=False,
                log_filename_override=worker_log_filename,
            )
            if executor:
                executor.shutdown(wait=True)

        logger.info("  医疗器械数据下载完成，成功=%d，失败=%d", medical_success, medical_error)

    logger.info("-" * 60)

    # 步骤6: 结果汇总和统计
    logger.info("步骤6: 结果汇总和统计")

    total_success = drug_success + medical_success
    total_error = drug_error + medical_error
    total_processed = total_success + total_error

    logger.info("  药物数据下载: 成功=%d，失败=%d", drug_success, drug_error)
    logger.info("  医疗器械数据下载: 成功=%d，失败=%d", medical_success, medical_error)
    logger.info("  总成功数: %d", total_success)
    logger.info("  总失败数: %d", total_error)
    logger.info("  总处理数: %d", total_processed)
    logger.info(
        "  总成功率: %.2f%%",
        (total_success / total_processed * 100) if total_processed > 0 else 0,
    )

    logger.info("-" * 60)

    return {
        "ok": True,
        "total": total_processed,
        "inserted": total_success,
        "skipped": 0,
        "error": total_error,
    }


def run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 数据下载 run 入口函数

    协调整个数据下载流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行下载任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True

    Returns:
        包含执行结果统计的字典
    """
    # 获取任务名称
    task_name = config.get("download", "name", fallback="数据下载")
    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    result = _run(logger, config, init_database)

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result
