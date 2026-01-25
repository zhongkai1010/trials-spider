"""CTR 数据解析 run：配置、初始化、多线程执行、汇总。"""

import logging
import queue
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from multiprocessing import cpu_count
from pathlib import Path
from typing import Any, Dict, List

from tqdm import tqdm

from common.log import remove_console_handlers, restore_handlers_from_config
from constants import APP_NAME
from database.db import initialize_database_and_table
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


def run(logger: logging.Logger, config: Any) -> Dict[str, Any]:
    """run(logger, config) -> {ok, total, inserted, skipped, error}"""
    task_name = config.get("parser", "name", fallback="数据解析")
    app_name = f"{APP_NAME}-{task_name}"

    logger.info("[%s] 开始执行", app_name)
    logger.info("-" * 60)

    config_path = Path(__file__).resolve().parent.parent / "config.ini"
    cfg = load_parser_config(config, config_path)

    parser_dir = cfg.get("parser_dir") or Path("")
    database_path = cfg.get("database_path") or Path("")
    if not parser_dir or not str(parser_dir).strip() or not database_path or not str(database_path).strip():
        logger.error("  解析目录或数据库路径未配置")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    if not Path(parser_dir).exists():
        logger.error("  解析目录不存在: %s", parser_dir)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    busy_timeout_ms = config.getint("database", "busy_timeout_ms", fallback=30000)

    try:
        database_path_str = initialize_database_and_table(
            logger=logger,
            database_path=Path(database_path),
            create_if_not_exists=cfg.get("create_if_not_exists", True),
            use_wal_mode=cfg.get("use_wal_mode", True),
            busy_timeout_ms=busy_timeout_ms,
        )
    except RuntimeError as e:
        logger.error("  数据库初始化失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    file_list = get_html_files(Path(parser_dir))
    file_list = process_and_validate_file_list(file_list, logger, sort_by="name", sort_order="asc")
    if file_list is None:
        logger.info("  没有需要处理的文件")
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    total_files = len(file_list)
    max_workers = cfg.get("max_workers")
    if max_workers is None:
        max_workers = cpu_count()
        logger.info("  %s", format_max_workers_auto_set(cpu_count(), max_workers))
    else:
        max_workers = int(max_workers)
    if max_workers < 1:
        max_workers = 1

    logger.info("  %s", format_avg_files_per_task(total_files, max_workers))
    logger.info("  %s", format_extra_files(total_files, max_workers))

    save_path = cfg.get("save_path")
    save_path_str = str(save_path) if save_path else None

    options = FileProcessOptions(
        database_path=database_path_str,
        delete_source_file=cfg.get("delete_source_file", False),
        save_path=save_path_str,
        use_wal_mode=cfg.get("use_wal_mode", True),
        busy_timeout_ms=busy_timeout_ms,
    )

    tasks = split_tasks(total_files, max_workers, start_index=0)
    file_list_str = [str(f) for f in file_list]
    task_args = [
        (file_list_str, start, end, i + 1, options)
        for i, (start, end) in enumerate(tasks)
    ]

    pbar = tqdm(total=total_files, desc=app_name, unit="文件", ncols=120, position=0, leave=True)
    progress_queue: queue.Queue[int | None] = queue.Queue()
    progress_thread = threading.Thread(
        target=progress_updater, args=(pbar, progress_queue, total_files), daemon=True
    )
    progress_thread.start()

    task_args_with_queue: List[tuple] = [a + (progress_queue,) for a in task_args]

    results: List[Dict] = []
    executor = None
    try:
        executor = ThreadPoolExecutor(max_workers=max_workers)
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
        logger.warning("  收到用户中断（Ctrl+C）")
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
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    finally:
        if executor:
            try:
                executor.shutdown(wait=True)
            except Exception:
                pass
        pbar.close()
        restore_handlers_from_config(logger, config, clear_all=False)

    total_success = sum(int(r.get(RESULT_KEY_SUCCESS_COUNT, 0)) for r in results if isinstance(r, dict))
    total_error = sum(int(r.get(RESULT_KEY_ERROR_COUNT, 0)) for r in results if isinstance(r, dict))
    logger.info("  %s", format_task_complete(total_success, total_error))

    logger.info("-" * 60)
    logger.info("[%s] 结束执行", app_name)

    return {
        "ok": True,
        "total": total_success + total_error,
        "inserted": total_success,
        "skipped": 0,
        "error": total_error,
    }
