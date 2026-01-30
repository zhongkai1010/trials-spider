"""CTR 数据抓取 run: 配置加载, 多线程执行, 结果汇总.

数据库由 main 中 run_with_database 统一初始化.
"""

import logging
from concurrent.futures import FIRST_COMPLETED, CancelledError, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from common.constants import RESULT_ERROR, RESULT_INSERTED, RESULT_OK, RESULT_SKIPPED, RESULT_TOTAL
from common.database import load_database_config
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.tqdm import create_tqdm
from common.worker import worker_run
from constants import APP_NAME
from utils.config import load_scraper_config
from utils.constants import (
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_TOTAL_PROCESSED,
)
from utils.thread import split_page_range

from .task import process_pages_range


def _run(
    section: str,
    config: Any,
    logger: logging.Logger,
) -> Dict[str, Any]:
    """CTR 数据抓取主流程. 数据库由 main 中 run_with_database 初始化."""
    # region 步骤1: 加载配置
    logger.info("步骤1: 加载配置")
    config_path = Path(__file__).resolve().parent.parent / "config.ini"
    scraper_config = load_scraper_config(config, config_path)
    database_config = load_database_config(config)
    log_config = load_log_config(config, section)

    app_name = f"{APP_NAME}-{scraper_config.get('name', '数据抓取')}"
    logger.info("-" * 60)
    # endregion

    # region 步骤2: 任务分配
    logger.info("步骤2: 任务分配")
    start_page = scraper_config.get("start_page", 1)
    end_page = scraper_config.get("end_page", 10)
    thread_count = scraper_config.get("thread_count", 5)

    tasks = split_page_range(start_page, end_page, thread_count)
    total_pages = end_page - start_page + 1
    logger.info("  总页数: %d", total_pages)
    logger.info("  并发数: %d", thread_count)
    logger.info("  任务数: %d", len(tasks))
    logger.info("-" * 60)
    # endregion

    # region 步骤3: 多线程执行抓取任务
    logger.info("步骤3: 多线程执行抓取任务")
    pbar = create_tqdm(total=total_pages, desc=app_name, unit="页")

    thread_args: List[Tuple] = [
        (start, end, i + 1, database_config, scraper_config, pbar, logger) for i, (start, end) in enumerate(tasks)
    ]

    results: List[dict] = []
    try:
        with ThreadPoolExecutor(max_workers=thread_count) as ex:
            futures = [ex.submit(process_pages_range, *a) for a in thread_args]
            remove_console_handlers(logger)
            remaining = set(futures)
            try:
                while remaining:
                    done, remaining = wait(remaining, timeout=0.1, return_when=FIRST_COMPLETED)
                    for f in done:
                        try:
                            results.append(f.result())
                        except CancelledError:
                            pass
                        except (ValueError, OSError, RuntimeError) as e:
                            logger.error("  线程执行异常: %s", e, exc_info=True)
                        except Exception as e:
                            logger.error("  线程未知异常: %s", e, exc_info=True)
            except KeyboardInterrupt:
                logger.warning("  收到用户中断(Ctrl+C), 正在停止...")
                for f in remaining:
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
    except KeyboardInterrupt:
        raise
    except Exception as e:
        logger.error("  多线程执行异常: %s", e, exc_info=True)
        return {RESULT_OK: False, RESULT_TOTAL: 0, RESULT_INSERTED: 0, RESULT_SKIPPED: 0, RESULT_ERROR: 0}
    finally:
        pbar.close()
        restore_handlers_from_config(logger, log_config)
    # endregion

    # region 步骤4: 结果汇总和统计
    logger.info("步骤4: 结果汇总和统计")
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
) -> Dict[str, Any]:
    return worker_run(section, config, run_func=_run, logger=logger)
