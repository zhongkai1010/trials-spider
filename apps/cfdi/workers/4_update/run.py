"""CFDI 数据更新 run 模块

提供 run 入口及 ThreadPoolExecutor 并发逻辑（由 common.worker.worker_run 统一调度）：
1. 加载配置和初始化
2. 准备下载目录
3. 执行药物/医疗器械数据更新（按 registration_number 升序，限制最大页数）
4. 结果汇总和统计
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common.database import SQLiteClient, database_config_from_config
from common.log import get_log_config_from_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run
from database.institution import (
    get_cfdi_institutions_unupdated_count_drug,
    get_cfdi_institutions_unupdated_count_medical_device,
)
from utils.config import load_update_config

from .task import task_drug, task_medical_device


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CFDI 数据更新主流程。数据库可由 main 中 run_with_database 预先初始化。"""
    # region 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    update_config = load_update_config(config, config_path, logger)
    database_config = database_config_from_config(config)
    logger.info("-" * 60)
    # endregion

    # region 步骤2: 准备下载目录
    logger.info("步骤2: 准备下载目录")

    download_path = update_config.download_path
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

    # 步骤3: 执行药物数据更新
    logger.info("步骤3: 执行药物数据更新")

    # 步骤3.1: 获取药物数据总数
    max_page_count = update_config.max_page_count

    with closing(SQLiteClient(database_config.database_path, database_config)) as db:
        drug_total_count = get_cfdi_institutions_unupdated_count_drug(db)
        # 限制最大页数
        drug_total_count = min(drug_total_count, max_page_count)

    if drug_total_count == 0:
        logger.info("  没有需要更新的药物数据")
        drug_success = 0
        drug_error = 0
    else:
        logger.info("  药物数据总数: %d（最大页数: %d）", drug_total_count, max_page_count)

        # 步骤3.2: 任务分配（使用 split_tasks 计算分页范围）
        thread_count = update_config.thread_count
        task_ranges = split_tasks(drug_total_count, thread_count, start_index=0)

        logger.info("  线程数: %d", thread_count)
        logger.info("  任务数: %d", len(task_ranges))
        logger.info("  任务分配:")
        for i, (start, end) in enumerate(task_ranges, 1):
            logger.info("    任务 %d: start_index=%d, end_index=%d", i, start, end)

        # 步骤3.3: 构建线程参数
        task_args: List[Tuple] = [
            (
                start,
                end - start + 1,  # end_index 是闭区间，limit = end - start + 1
                i + 1,
                update_config,
                database_config,
                logger,
            )
            for i, (start, end) in enumerate(task_ranges)
        ]

        # 步骤3.4: 并发执行下载任务
        logger.info("-" * 60)

        executor = None
        drug_results: List[Dict[str, int]] = []
        drug_success = 0
        drug_error = 0

        try:
            executor = ThreadPoolExecutor(max_workers=thread_count)
            future_to_args = {executor.submit(task_drug, *args): args for args in task_args}
            logger.info("  开始执行药物数据更新任务...")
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
            raise SystemExit("用户中断更新任务")
        except SystemExit:
            logger.warning("  收到系统退出信号")
            if executor:
                executor.shutdown(wait=False)
            raise
        except Exception as e:
            logger.error("  药物数据更新异常: %s", e, exc_info=True)
            if executor:
                executor.shutdown(wait=False)
            raise
        finally:
            worker_log_filename = update_config.log_filename.strip() or None
            log_config = get_log_config_from_config(config, section=section)
            if worker_log_filename is not None:
                log_config = replace(log_config, log_filename=worker_log_filename)
            log_config = replace(log_config, clear_all=False)
            restore_handlers_from_config(logger, log_config)
            if executor:
                executor.shutdown(wait=True)

        logger.info("  药物数据更新完成，成功=%d，失败=%d", drug_success, drug_error)

    logger.info("-" * 60)

    # 步骤4: 执行医疗器械数据更新
    logger.info("步骤4: 执行医疗器械数据更新")

    # 步骤4.1: 获取医疗器械数据总数
    with closing(SQLiteClient(database_config.database_path, database_config)) as db:
        medical_total_count = get_cfdi_institutions_unupdated_count_medical_device(db)
        # 限制最大页数
        medical_total_count = min(medical_total_count, max_page_count)

    if medical_total_count == 0:
        logger.info("  没有需要更新的医疗器械数据")
        medical_success = 0
        medical_error = 0
    else:
        logger.info("  医疗器械数据总数: %d（最大页数: %d）", medical_total_count, max_page_count)

        # 步骤4.2: 任务分配（使用 split_tasks 计算分页范围）
        thread_count = update_config.thread_count
        task_ranges = split_tasks(medical_total_count, thread_count, start_index=0)

        logger.info("  线程数: %d", thread_count)
        logger.info("  任务数: %d", len(task_ranges))
        logger.info("  任务分配:")
        for i, (start, end) in enumerate(task_ranges, 1):
            logger.info("    任务 %d: start_index=%d, end_index=%d", i, start, end)

        # 步骤4.3: 构建线程参数
        task_args = [
            (
                start,
                end - start + 1,  # end_index 是闭区间，limit = end - start + 1
                i + 1,
                update_config,
                database_config,
                logger,
            )
            for i, (start, end) in enumerate(task_ranges)
        ]

        # 步骤4.4: 并发执行下载任务
        logger.info("-" * 60)
        remove_console_handlers(logger)
        executor = None
        medical_results: List[Dict[str, int]] = []
        medical_success = 0
        medical_error = 0

        try:
            executor = ThreadPoolExecutor(max_workers=thread_count)
            future_to_args = {executor.submit(task_medical_device, *args): args for args in task_args}
            logger.info("  开始执行医疗器械数据更新任务...")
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
            raise SystemExit("用户中断更新任务")
        except SystemExit:
            logger.warning("  收到系统退出信号")
            if executor:
                executor.shutdown(wait=False)
            raise
        except Exception as e:
            logger.error("  医疗器械数据更新异常: %s", e, exc_info=True)
            if executor:
                executor.shutdown(wait=False)
            raise
        finally:
            worker_log_filename = update_config.log_filename.strip() or None
            log_config = get_log_config_from_config(config, section=section)
            if worker_log_filename is not None:
                log_config = replace(log_config, log_filename=worker_log_filename)
            log_config = replace(log_config, clear_all=False)
            restore_handlers_from_config(logger, log_config)
            if executor:
                executor.shutdown(wait=True)

        logger.info("  医疗器械数据更新完成，成功=%d，失败=%d", medical_success, medical_error)

    logger.info("-" * 60)

    # 步骤5: 结果汇总和统计
    logger.info("步骤5: 结果汇总和统计")

    total_success = drug_success + medical_success
    total_error = drug_error + medical_error
    total_processed = total_success + total_error

    logger.info("  药物数据更新: 成功=%d，失败=%d", drug_success, drug_error)
    logger.info("  医疗器械数据更新: 成功=%d，失败=%d", medical_success, medical_error)
    logger.info("  总成功数: %d", total_success)
    logger.info("  总失败数: %d", total_error)
    logger.info("  总处理数: %d", total_processed)
    logger.info(
        "  总成功率: %.2f%%",
        (total_success / total_processed * 100) if total_processed > 0 else 0,
    )

    return {
        "ok": True,
        "total": total_processed,
        "inserted": total_success,
        "skipped": 0,
        "error": total_error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """CFDI 数据更新 run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
