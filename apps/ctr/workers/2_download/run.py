"""CTR 页面下载 run: 配置加载, 多线程执行, 汇总.

数据库由 main 中 run_with_database 统一初始化.
"""

import contextlib
import logging
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any, List, Optional, Tuple

from common.constants import RESULT_ERROR, RESULT_INSERTED, RESULT_OK, RESULT_SKIPPED, RESULT_TOTAL
from common.database import SQLiteClient, load_database_config
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.tqdm import create_tqdm
from common.worker import worker_run
from constants import APP_NAME
from database.trials import get_ctr_trials_undownloaded_count
from utils.config import load_download_config

from ._constants import (
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_TOTAL_PROCESSED,
)
from ._log_fmt import format_task_range
from .task import task


def _run(
    section: str,
    config: Any,
    logger: logging.Logger,
) -> dict:
    """CTR 页面下载主流程. 数据库由 main 中 run_with_database 初始化."""
    # region 步骤1: 加载配置
    logger.info("步骤1: 加载配置")
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    download_config = load_download_config(config, config_path)
    database_config = load_database_config(config)
    log_config = load_log_config(config, section)
    app_name = f"{APP_NAME}-{download_config.get('name', '页面下载')}"
    logger.info("-" * 60)
    # endregion

    # region 步骤2: 下载目录初始化
    logger.info("步骤2: 下载目录初始化")
    download_path = download_config.get("download_path") or Path("")
    if not download_path or not str(download_path).strip():
        logger.error("  下载路径未配置")
        return {RESULT_OK: False, RESULT_TOTAL: 0, RESULT_INSERTED: 0, RESULT_SKIPPED: 0, RESULT_ERROR: 0}
    try:
        download_path.mkdir(parents=True, exist_ok=True)
        logger.info("  下载目录初始化成功")
    except OSError as e:
        logger.error("  下载目录创建失败: %s", e)
        return {RESULT_OK: False, RESULT_TOTAL: 0, RESULT_INSERTED: 0, RESULT_SKIPPED: 0, RESULT_ERROR: 0}
    logger.info("-" * 60)
    # endregion

    # region 步骤3: 获取未下载数据数量
    logger.info("步骤3: 获取未下载数据数量")
    with contextlib.closing(SQLiteClient(database_config.database_path, database_config)) as db:
        total_count = get_ctr_trials_undownloaded_count(db)

    if total_count == 0:
        logger.info("  没有需要下载的数据")
        logger.info("-" * 60)
        return {RESULT_OK: True, RESULT_TOTAL: 0, RESULT_INSERTED: 0, RESULT_SKIPPED: 0, RESULT_ERROR: 0}
    # endregion

    # region 步骤4: 任务分配
    logger.info("步骤4: 任务分配")
    thread_count = download_config.get("thread_count", 10)
    base_url = download_config.get("base_url", "")
    tasks_ranges = split_tasks(total_count, thread_count, start_index=0)
    logger.info("  未下载总数=%d, 任务数=%d", total_count, len(tasks_ranges))
    for i, (s, e) in enumerate(tasks_ranges, 1):
        logger.info(format_task_range(i, s, e, e - s + 1))
    logger.info("-" * 60)
    # endregion

    # region 步骤5: 多线程执行下载任务
    logger.info("步骤5: 多线程执行下载任务")
    remove_console_handlers(logger)
    pbar = create_tqdm(total=total_count, desc=app_name, unit="条")
    thread_args_with_pbar: List[Tuple] = [
        (s, e + 1, i, database_config, base_url, Path(download_path), download_config, logger, pbar)
        for i, (s, e) in enumerate(tasks_ranges, 1)
    ]

    results: List[dict] = []
    futures: List[Any] = []
    try:
        with ThreadPoolExecutor(max_workers=thread_count) as ex:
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
        logger.warning("  收到用户中断(Ctrl+C), 正在停止...")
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
        restore_handlers_from_config(logger, log_config)
    # endregion

    # region 步骤6: 结果汇总和统计
    logger.info("步骤6: 结果汇总和统计")
    total_success = sum(int(r.get(RESULT_KEY_SUCCESS_COUNT, 0)) for r in results if isinstance(r, dict))
    total_error = sum(int(r.get(RESULT_KEY_ERROR_COUNT, 0)) for r in results if isinstance(r, dict))
    total_processed = sum(int(r.get(RESULT_KEY_TOTAL_PROCESSED, 0)) for r in results if isinstance(r, dict))

    logger.info("  总处理数: %d", total_processed)
    logger.info("  成功数: %d", total_success)
    logger.info("  错误数: %d", total_error)
    logger.info("-" * 60)
    # endregion

    return {
        RESULT_OK: True,
        RESULT_TOTAL: total_processed,
        RESULT_INSERTED: total_success,
        RESULT_SKIPPED: 0,
        RESULT_ERROR: total_error,
    }


def run(
    section: str,
    config: Any,
    logger: Optional[logging.Logger] = None,
) -> dict:
    return worker_run(section, config, run_func=_run, logger=logger)
