"""CTR 数据解析 run: 配置加载, 多线程执行, 汇总.

数据库由 main 中 run_with_database 统一初始化.
"""

import logging
import queue
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from multiprocessing import cpu_count
from pathlib import Path
from typing import Any, Dict, List, Optional

from common.constants import (
    RESULT_ERROR,
    RESULT_INSERTED,
    RESULT_OK,
    RESULT_SKIPPED,
    RESULT_TOTAL,
    WORKER_NAME,
)
from common.database import load_database_config
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.tqdm import create_tqdm
from common.worker import worker_run
from constants import APP_NAME
from utils.config import load_parser_config
from utils.constants import RESULT_KEY_ERROR_COUNT, RESULT_KEY_SUCCESS_COUNT
from utils.file import get_html_files, process_and_validate_file_list
from utils.log import (
    format_avg_files_per_task,
    format_extra_files,
    format_max_workers_auto_set,
    format_task_complete,
)
from utils.process import progress_updater, split_tasks

from .task import FileProcessOptions, process_files_range


def _run(
    section: str,
    config: Any,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """CTR 数据解析主流程. 数据库由 main 中 run_with_database 初始化."""
    # region 步骤1: 加载配置
    logger.info("步骤1: 加载配置")
    config_path = Path(__file__).resolve().parent.parent / "config.ini"
    parser_config = load_parser_config(config, config_path)
    database_config = load_database_config(config)
    log_config = load_log_config(config, section)
    app_name = f"{APP_NAME}-{config.get('parser', WORKER_NAME, fallback='数据解析')}"
    logger.info("-" * 60)
    # endregion

    # region 步骤2: 获取文件列表
    logger.info("步骤2: 获取文件列表")
    parser_dir = parser_config.get("parser_dir") or Path("")
    if not parser_dir or not str(parser_dir).strip():
        logger.error("  解析目录未配置")
        return {RESULT_OK: False, RESULT_TOTAL: 0, RESULT_INSERTED: 0, RESULT_SKIPPED: 0, RESULT_ERROR: 0}
    if not Path(parser_dir).exists():
        logger.error("  解析目录不存在: %s", parser_dir)
        return {RESULT_OK: False, RESULT_TOTAL: 0, RESULT_INSERTED: 0, RESULT_SKIPPED: 0, RESULT_ERROR: 0}

    file_list = get_html_files(Path(parser_dir))
    file_list = process_and_validate_file_list(file_list, logger, sort_by="name", sort_order="asc")
    if file_list is None:
        logger.info("  没有需要处理的文件")
        logger.info("-" * 60)
        return {RESULT_OK: True, RESULT_TOTAL: 0, RESULT_INSERTED: 0, RESULT_SKIPPED: 0, RESULT_ERROR: 0}
    logger.info("-" * 60)
    # endregion

    # region 步骤3: 任务分配
    logger.info("步骤3: 任务分配")
    total_files = len(file_list)
    thread_count = parser_config.get("thread_count")
    if thread_count is None:
        thread_count = cpu_count()
        logger.info("  %s", format_max_workers_auto_set(cpu_count(), thread_count))
    else:
        thread_count = int(thread_count)
    if thread_count < 1:
        thread_count = 1

    logger.info("  %s", format_avg_files_per_task(total_files, thread_count))
    logger.info("  %s", format_extra_files(total_files, thread_count))
    logger.info("-" * 60)
    # endregion

    # region 步骤4: 多线程执行解析任务
    logger.info("步骤4: 多线程执行解析任务")
    save_path = parser_config.get("save_path")
    save_path_str = str(save_path) if save_path else None

    options = FileProcessOptions(
        database_path=database_config.database_path,
        delete_source_file=parser_config.get("delete_source_file", False),
        save_path=save_path_str,
        use_wal_mode=database_config.use_wal_mode,
        busy_timeout_ms=database_config.busy_timeout_ms,
    )

    tasks = split_tasks(total_files, thread_count, start_index=0)
    file_list_str = [str(f) for f in file_list]
    task_args = [(file_list_str, start, end, i + 1, options) for i, (start, end) in enumerate(tasks)]

    pbar = create_tqdm(total=total_files, desc=app_name, unit="文件")
    progress_queue: queue.Queue[int | None] = queue.Queue()
    progress_thread = threading.Thread(target=progress_updater, args=(pbar, progress_queue, total_files), daemon=True)
    progress_thread.start()

    task_args_with_queue: List[tuple] = [a + (progress_queue,) for a in task_args]

    results: List[Dict] = []
    executor = None
    try:
        executor = ThreadPoolExecutor(max_workers=thread_count)
        remove_console_handlers(logger)
        future_to_a = {executor.submit(process_files_range, *a): a for a in task_args_with_queue}
        for future in as_completed(future_to_a):
            try:
                results.append(future.result())
            except Exception as e:
                logger.error("  处理异常: %s", e, exc_info=True)
        progress_queue.put(None)
        progress_thread.join(timeout=2)
    except KeyboardInterrupt:
        logger.warning("  收到用户中断(Ctrl+C)")
        if executor:
            executor.shutdown(wait=False)
        progress_queue.put(None)
        progress_thread.join(timeout=1)
        pbar.close()
        raise
    except Exception as e:
        logger.error("  执行异常: %s", e, exc_info=True)
        if executor:
            executor.shutdown(wait=False)
        progress_queue.put(None)
        progress_thread.join(timeout=1)
        pbar.close()
        return {RESULT_OK: False, RESULT_TOTAL: 0, RESULT_INSERTED: 0, RESULT_SKIPPED: 0, RESULT_ERROR: 0}
    finally:
        if executor:
            try:
                executor.shutdown(wait=True)
            except Exception:
                pass
        pbar.close()
        restore_handlers_from_config(logger, log_config)
    # endregion

    # region 步骤5: 结果汇总和统计
    logger.info("步骤5: 结果汇总和统计")
    total_success = sum(int(r.get(RESULT_KEY_SUCCESS_COUNT, 0)) for r in results if isinstance(r, dict))
    total_error = sum(int(r.get(RESULT_KEY_ERROR_COUNT, 0)) for r in results if isinstance(r, dict))
    logger.info("  %s", format_task_complete(total_success, total_error))
    logger.info("-" * 60)
    # endregion

    return {
        RESULT_OK: True,
        RESULT_TOTAL: total_success + total_error,
        RESULT_INSERTED: total_success,
        RESULT_SKIPPED: 0,
        RESULT_ERROR: total_error,
    }


def run(
    section: str,
    config: Any,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    return worker_run(section, config, run_func=_run, logger=logger)
