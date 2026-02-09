"""CFDI 数据解析 run 模块

提供 run 入口及执行逻辑（由 common.worker.worker_run 统一调度）：
1. 加载配置和初始化
2. 检查 cfdi_institutions 中 is_update=1 且 is_deleted=0 的数量须为 0 才执行，否则跳过
3. 从下载目录 glob *.html 得到待解析列表，分解任务并并发执行解析
4. 结果汇总
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, Optional

from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_form_section
from common.thread import split_tasks
from common.worker import worker_run
from database.institution import get_cfdi_institutions_not_updated_not_deleted_count
from utils.config import load_parser_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CFDI 数据解析主流程。仅当 is_update=1 且 is_deleted=0 的数量为 0 时执行。"""
    # region 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    try:
        parser_config = load_parser_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    download_dir = Path(parser_config.download_dir)
    thread_count = parser_config.thread_count

    logger.info("-" * 60)
    # endregion

    # region 步骤2: 检查是否可执行（is_update=1 且 is_deleted=0 的数量须为 0）
    logger.info("步骤2: 检查是否可执行（is_update=1 且 is_deleted=0 的数量须为 0）")
    try:
        with closing(SQLiteClient(parser_config.database_path, parser_config)) as db:
            updated_count = get_cfdi_institutions_not_updated_not_deleted_count(db)
        if updated_count > 0:
            logger.info(
                "  cfdi_institutions 中 is_update=1 且 is_deleted=0 的数量为 %d，大于 0，跳过本 worker",
                updated_count,
            )
            return {"ok": True, "total": 0, "inserted": 0, "skipped": 1, "error": 0}
    except Exception as e:
        logger.error("  查询数据库失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("  条件满足，继续执行")
    logger.info("-" * 60)
    # endregion

    # region 步骤3: 从下载目录获取 HTML 文件并分解任务
    logger.info("步骤3: 从下载目录获取 HTML 并分解任务")

    html_files = [f for f in download_dir.glob("*.html") if f.is_file()]
    registration_numbers = [f.stem for f in html_files]
    total_count = len(registration_numbers)

    if total_count == 0:
        logger.info("  下载目录下无 HTML 文件: %s", download_dir)
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 1, "error": 0}

    logger.info("  待解析文件数: %d", total_count)

    task_ranges = split_tasks(total_count, thread_count, start_index=0)
    logger.info("  线程数: %d，任务数: %d", thread_count, len(task_ranges))
    for i, (s, e) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: start_index=%d, end_index=%d", i, s, e)
    logger.info("-" * 60)
    # endregion

    # region 步骤4: 并发执行解析任务
    logger.info("步骤4: 并发执行解析任务")

    parser_success = 0
    parser_error = 0

    try:
        remove_console_handlers(logger)
        executor = ThreadPoolExecutor(max_workers=thread_count)
        try:
            futures = {
                executor.submit(
                    task,
                    registration_numbers[s : e + 1],
                    parser_config,
                    logger,
                    i,
                ): (s, e)
                for i, (s, e) in enumerate(task_ranges, 1)
            }
            for future in as_completed(futures):
                s, e, _files = future.result()
                parser_success += s
                parser_error += e
        except KeyboardInterrupt:
            logger.warning("\n" + "-" * 60)
            logger.warning("  收到中断信号（Ctrl+C）")
            logger.warning("-" * 60)
            executor.shutdown(wait=False)
            raise
        finally:
            executor.shutdown(wait=True)
        logger.info("  解析任务完成，成功=%d，失败=%d", parser_success, parser_error)
    except Exception as e:
        logger.error("  解析任务失败: %s", e, exc_info=True)
    finally:
        worker_log_filename = (parser_config.log_filename or "").strip() or None
        log_config = load_log_config(config, section=section)
        if worker_log_filename is not None:
            log_config = replace(log_config, log_filename=worker_log_filename)
        log_config = replace(log_config, clear_all=False)
        restore_handlers_form_section(logger, config, section)
    logger.info("-" * 60)
    # endregion

    # region 步骤5: 结果汇总
    logger.info("步骤5: 结果汇总")

    total_processed = parser_success + parser_error
    logger.info("  解析任务: 成功=%d，失败=%d", parser_success, parser_error)
    logger.info("  总处理数: %d", total_processed)
    logger.info(
        "  总成功率: %.2f%%",
        (parser_success / total_processed * 100) if total_processed > 0 else 0,
    )

    return {
        "ok": True,
        "total": total_processed,
        "inserted": parser_success,
        "skipped": 0,
        "error": parser_error,
    }
    # endregion


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """CFDI 数据解析 run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
