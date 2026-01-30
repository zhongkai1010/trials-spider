"""CTR 数据抓取 run：配置、初始化、多线程执行、汇总。"""

import logging
from concurrent.futures import FIRST_COMPLETED, CancelledError, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any, Dict, List, Tuple

from tqdm import tqdm

from common.log import remove_console_handlers, restore_handlers_from_config
from constants import APP_NAME
from database.db import initialize_database_and_table
from utils.config import load_scraper_config
from utils.constants import (
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_TOTAL_PROCESSED,
)
from utils.thread import split_page_range

from .task import process_pages_range


def run(logger: logging.Logger, config: Any) -> Dict[str, Any]:
    """run(logger, config) -> {ok, total, inserted, skipped, error}"""
    task_name = config.get("scraper", "name", fallback="数据抓取")
    app_name = f"{APP_NAME}-{task_name}"

    logger.info("[%s] 开始执行", app_name)
    logger.info("-" * 60)

    config_path = Path(__file__).resolve().parent.parent / "config.ini"
    cfg = load_scraper_config(config, config_path)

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

    start_page = cfg.get("start_page", 1)
    end_page = cfg.get("end_page", 10)
    max_workers = cfg.get("max_workers", 5)
    base_url = cfg.get("base_url", "")

    tasks = split_page_range(start_page, end_page, max_workers)
    total_pages = end_page - start_page + 1

    pbar = tqdm(total=total_pages, desc=app_name, unit="页", ncols=120, position=0, leave=True)

    thread_args: List[Tuple] = [
        (start, end, i + 1, database_path_str, base_url, cfg, pbar, logger)
        for i, (start, end) in enumerate(tasks)
    ]

    results: List[dict] = []
    try:
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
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
                logger.warning("  收到用户中断（Ctrl+C），正在停止...")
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
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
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
