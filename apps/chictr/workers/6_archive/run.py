"""ChiCTR 文件归档 run 模块。

职责：
1. 加载配置和初始化
2. 根据配置读取下载目录所有 html 文件，打印文件总数
3. 根据配置线程数和文件总数，计算任务分配范围
4. 开启多线程执行范围任务
5. 将 ctr_trials_details 全部数据 is_parsed 置为 0
6. 汇总结果
"""

import logging
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from configparser import ConfigParser
from multiprocessing import cpu_count
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

from apps.chictr.database.trials_details import reset_all_is_parsed
from apps.chictr.utils.config import load_archive_config
from apps.chictr.utils.types import ArchiveConfig
from common.database import SQLiteClient
from common.file import get_html_files
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run

from .task import task

# 与 task.task 返回值一致：total_processed/success/error 为 int，error_details 为 List[Dict[str, str]]
ArchiveTaskResult = Dict[str, Union[int, List[Dict[str, str]]]]


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """ChiCTR 文件归档主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        archive_config = load_archive_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    download_dir = Path(archive_config.download_dir or "").resolve()
    if not download_dir.as_posix().strip():
        logger.error("  下载目录未配置或为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if not download_dir.exists() or not download_dir.is_dir():
        logger.error("  下载目录不存在或不是目录: %s", download_dir)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    log_config = load_log_config(config, section, log_filename=archive_config.log_filename)
    logger.info("  下载目录: %s", download_dir)
    logger.info("  归档目录: %s", archive_config.archive_dir or "")
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 根据配置读取下载目录所有 html 文件，打印文件总数

    logger.info("步骤2: 根据配置读取下载目录所有 html 文件")
    raw_files = get_html_files(download_dir)
    if not raw_files:
        logger.info("  没有需要归档的 html 文件")
        logger.info("-" * 60)
        return _reset_is_parsed_and_return(archive_config, logger, 0, 0, 0)

    file_list: List[Path] = sorted(raw_files, key=lambda p: p.name)
    total_files = len(file_list)
    logger.info("  文件总数: %d", total_files)
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 根据配置线程数和文件总数，计算任务分配范围

    logger.info("步骤3: 根据线程数和文件总数计算任务分配范围")
    thread_count = getattr(archive_config, "thread_count", None)
    if thread_count is None:
        thread_count = cpu_count() or 1
        logger.info("  线程数: 自动 = %d", thread_count)
    else:
        thread_count = max(1, int(thread_count))
        logger.info("  线程数: %d", thread_count)

    task_ranges: List[Tuple[int, int]] = split_tasks(total_files, thread_count, start_index=0)
    logger.info("  任务数: %d", len(task_ranges))
    logger.info("  任务范围明细（索引闭区间 [start, end]）:")
    for i, (start_idx, end_idx) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: [%d, %d] (条数: %d)", i, start_idx, end_idx, end_idx - start_idx + 1)
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 开启多线程执行范围任务

    logger.info("步骤4: 开启多线程执行归档任务")
    remove_console_handlers(logger)

    results: List[ArchiveTaskResult] = []
    futures: List[Future[ArchiveTaskResult]] = []

    try:
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            for i, (start_idx, end_idx) in enumerate(task_ranges, 1):
                futures.append(
                    executor.submit(
                        task,
                        start_idx,
                        end_idx,
                        i,
                        archive_config,
                        logger,
                        file_list,
                    )
                )

            pending = set(futures)
            while pending:
                done, pending = wait(pending, timeout=0.1, return_when=FIRST_COMPLETED)
                for f in done:
                    try:
                        res = f.result()
                        if isinstance(res, dict):
                            results.append(res)
                    except Exception as e:
                        logger.error("  线程执行异常: %s", e, exc_info=True)
    finally:
        restore_handlers_from_config(logger, log_config)

    logger.info("-" * 60)

    # endregion

    # region 步骤5: 将 ctr_trials_details 全部数据 is_parsed 置为 0

    logger.info("步骤5: 将 ctr_trials_details 全部记录 is_parsed 置为 0")
    def _int(v: Union[int, List[Dict[str, str]]], default: int = 0) -> int:
        return int(v) if isinstance(v, int) else default

    total_archived = sum(_int(r.get("success", 0)) for r in results)
    total_archive_error = sum(_int(r.get("error", 0)) for r in results)
    total_archive_processed = sum(_int(r.get("total_processed", 0)) for r in results)

    rows_updated = 0
    db = SQLiteClient(archive_config.database_path, archive_config)
    try:
        rows_updated = reset_all_is_parsed(db)
        logger.info("  已更新 is_parsed=0 的记录数: %d", rows_updated)
    except Exception as e:
        logger.error("  更新 is_parsed 失败: %s", e)
    finally:
        try:
            db.close()
        except Exception:
            pass
    logger.info("-" * 60)

    # endregion

    # region 步骤6: 汇总结果

    logger.info("步骤6: 汇总结果")
    logger.info("  归档处理文件数: %d", total_archive_processed)
    logger.info("  归档成功: %d", total_archived)
    logger.info("  归档失败: %d", total_archive_error)
    logger.info("  ctr_trials_details is_parsed 置 0 行数: %d", rows_updated)
    if total_archive_processed > 0:
        logger.info(
            "  归档成功率: %.2f%%",
            (total_archived / total_archive_processed * 100),
        )
    all_error_details: List[Dict[str, str]] = []
    for r in results:
        details = r.get("error_details") or []
        if isinstance(details, list):
            all_error_details.extend(details)
    if all_error_details:
        logger.info("  失败明细（文件 / 原因）:")
        for item in all_error_details[:50]:
            f = item.get("file", "")
            reason = item.get("reason", "")
            logger.info("    %s: %s", f or "(未配置)", reason)
        if len(all_error_details) > 50:
            logger.info("    ... 共 %d 条失败记录", len(all_error_details))
    logger.info("-" * 60)

    # endregion

    return {
        "ok": total_archive_error == 0,
        "total": total_archive_processed,
        "inserted": total_archived,
        "skipped": 0,
        "error": total_archive_error,
    }


def _reset_is_parsed_and_return(
    archive_config: ArchiveConfig,
    logger: logging.Logger,
    total_archive_processed: int,
    total_archived: int,
    total_archive_error: int,
) -> Dict[str, int | bool]:
    """无文件时仅执行步骤5（is_parsed 置 0）并返回结果。"""
    logger.info("步骤5: 将 ctr_trials_details 全部记录 is_parsed 置为 0")
    rows_updated = 0
    db = SQLiteClient(archive_config.database_path, archive_config)
    try:
        rows_updated = reset_all_is_parsed(db)
        logger.info("  已更新 is_parsed=0 的记录数: %d", rows_updated)
    except Exception as e:
        logger.error("  更新 is_parsed 失败: %s", e)
    finally:
        try:
            db.close()
        except Exception:
            pass
    logger.info("-" * 60)
    logger.info("步骤6: 汇总结果")
    logger.info("  归档处理文件数: %d", total_archive_processed)
    logger.info("  ctr_trials_details is_parsed 置 0 行数: %d", rows_updated)
    logger.info("-" * 60)
    return {
        "ok": True,
        "total": total_archive_processed,
        "inserted": total_archived,
        "skipped": 0,
        "error": total_archive_error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """ChiCTR 文件归档 run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
