"""CTR 页面下载 run：配置、初始化、多线程执行、汇总。"""

import logging
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any, List, Tuple

from tqdm import tqdm

from common.log import remove_console_handlers, restore_handlers_from_config
from common.sqlite import DatabaseConfig, SQLiteClient
from common.thread import split_tasks
from constants import APP_NAME
from database.db import initialize_database_and_table
from database.trials import get_ctr_trials_undownloaded_count
from utils.config import load_download_config

from ._constants import (
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_TOTAL_PROCESSED,
)
from ._log_fmt import format_task_range
from .task import task


def run(logger: logging.Logger, config: Any) -> dict:
    """run(logger, config) -> {ok, total, inserted, skipped, error}"""
    task_name = config.get("download", "name", fallback="页面下载")
    app_name = f"{APP_NAME}-{task_name}"

    logger.info("[%s] 开始执行", app_name)
    logger.info("-" * 60)

    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    cfg = load_download_config(config, config_path)

    database_path = cfg.get("database_path") or Path("")
    if not database_path or not str(database_path).strip():
        logger.error("  数据库路径未配置")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    try:
        database_path_str = initialize_database_and_table(
            logger=logger,
            database_path=Path(database_path),
            create_if_not_exists=cfg.get("create_if_not_exists", True),
            use_wal_mode=cfg.get("use_wal_mode", True),
            busy_timeout_ms=cfg.get("busy_timeout_ms", 30000),
        )
    except RuntimeError as e:
        logger.error("  数据库初始化失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    download_path = cfg.get("download_path") or Path("")
    if not download_path or not str(download_path).strip():
        logger.error("  下载路径未配置")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    try:
        download_path.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        logger.error("  下载目录创建失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    db_config = DatabaseConfig(use_wal_mode=cfg.get("use_wal_mode", True), create_if_not_exists=False)
    db = SQLiteClient(database_path_str, db_config)
    try:
        total_count = get_ctr_trials_undownloaded_count(db)
    finally:
        db.close()

    if total_count == 0:
        logger.info("  没有需要下载的数据")
        logger.info("-" * 60)
        logger.info("[%s] 结束执行", app_name)
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    max_workers = cfg.get("max_workers", 10)
    base_url = cfg.get("base_url", "")
    tasks_ranges = split_tasks(total_count, max_workers, start_index=0)
    logger.info("  未下载总数=%d，任务数=%d", total_count, len(tasks_ranges))
    for i, (s, e) in enumerate(tasks_ranges, 1):
        logger.info(format_task_range(i, s, e, e - s + 1))

    # (start, end) 闭区间 -> process 需要 end_index 不包含，传 end+1
    thread_args: List[Tuple] = [
        (s, e + 1, i, database_path_str, base_url, Path(download_path), cfg, logger, None)
        for i, (s, e) in enumerate(tasks_ranges, 1)
    ]

    remove_console_handlers(logger)
    pbar = tqdm(total=total_count, desc=app_name, unit="页", ncols=120, leave=True)
    thread_args_with_pbar = [
        (s, end_ex, tid, database_path_str, base_url, dp, cfg, logger, pbar)
        for s, end_ex, tid, database_path_str, base_url, dp, cfg, logger, _ in thread_args
    ]

    results: List[dict] = []
    futures: List[Any] = []
    try:
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            futures = [ex.submit(task, *a) for a in thread_args_with_pbar]
            remaining = set(futures)
            while remaining:
                done, remaining = wait(remaining, timeout=0.1, return_when=FIRST_COMPLETED)
                for f in done:
                    try:
                        results.append(f.result())
                    except (ValueError, OSError, RuntimeError) as e:
                        logger.error("  线程执行异常: %s", e)
                    except Exception as e:
                        logger.error("  线程未知异常: %s", e, exc_info=True)
    except KeyboardInterrupt:
        logger.warning("  收到用户中断（Ctrl+C），正在停止...")
        for f in futures:
            f.cancel()
        for f in futures:
            if f.done():
                try:
                    r = f.result()
                    if r not in results:
                        results.append(r)
                except Exception:
                    pass
        raise
    finally:
        pbar.close()
        restore_handlers_from_config(logger, config, clear_all=False)

    total_success = sum(int(r.get(RESULT_KEY_SUCCESS_COUNT, 0)) for r in results if isinstance(r, dict))
    total_error = sum(int(r.get(RESULT_KEY_ERROR_COUNT, 0)) for r in results if isinstance(r, dict))
    total_processed = sum(int(r.get(RESULT_KEY_TOTAL_PROCESSED, 0)) for r in results if isinstance(r, dict))

    logger.info("-" * 60)
    logger.info("[%s] 结束执行", app_name)

    return {
        "ok": True,
        "total": total_processed,
        "inserted": total_success,
        "skipped": 0,
        "error": total_error,
    }
