"""NMPA 上市药品（上市后变更公示）run 模块。

步骤1: 加载配置和初始化
步骤2: 获取总页数（getPostMarketList）
步骤3: 按页划分任务范围
步骤4: 多线程按页拉取列表并写入 cde_market_drug（各子任务开头先并行分片拉取详情）
步骤5: 汇总结果（含各线程详情成功/失败计数）

数据库由 main 中 run_with_database 初始化。
"""

import logging
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from configparser import ConfigParser
from typing import Any, Dict, List, Optional, Tuple

from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run
from utils.config import load_market_config
from utils.page_market import get_market_pagination_meta

from .task import run_market_drug_details_only_parallel, task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """上市后变更公示抓取主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        worker_config = load_market_config(config, logger)
    except Exception as exc:
        logger.error("  加载配置失败: %s", exc)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 1, "detail_ok": 0, "detail_error": 0}

    thread_count = max(1, int(getattr(worker_config, "thread_count", 5) or 5))

    target_url = (worker_config.target_url or "").strip()
    if not target_url:
        logger.warning("  target_url 未配置，跳过列表抓取")
        logger.info("  仅执行详情补全（多线程，is_downloaded=0）")
        detail_stats = run_market_drug_details_only_parallel(
            worker_config, logger, thread_count=thread_count
        )
        logger.info("步骤5: 汇总结果")
        logger.info(
            "  详情: 成功 %d, 失败 %d",
            detail_stats["detail_ok"],
            detail_stats["detail_error"],
        )
        logger.info("-" * 60)
        return {
            "ok": detail_stats["detail_error"] == 0,
            "total": 0,
            "inserted": 0,
            "skipped": 0,
            "error": 0,
            **detail_stats,
        }

    log_config = load_log_config(config, section)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 获取总页数

    logger.info("步骤2: 获取总页数")
    total_pages, total_records = get_market_pagination_meta(
        browser_config=worker_config,
        target_url=target_url,
        logger=logger,
    )
    logger.info("  接口返回总条数 total: %d, 总页数 pages: %d", total_records, total_pages)
    max_pages = int(getattr(worker_config, "max_pages", -1) or -1)
    pages_to_process = total_pages if max_pages == -1 else min(max_pages, total_pages)
    logger.info("  实际处理页数: %d（max_pages=%d）", pages_to_process, max_pages)
    if pages_to_process <= 0:
        logger.info("  没有需要处理的列表页，跳过步骤3、步骤4")
        logger.info("-" * 60)
        logger.info("  仅执行详情补全（多线程，is_downloaded=0）")
        detail_stats = run_market_drug_details_only_parallel(
            worker_config, logger, thread_count=thread_count
        )
        logger.info("-" * 60)
        logger.info("步骤5: 汇总结果")
        logger.info("  列表: 无新增抓取")
        logger.info(
            "  详情: 成功 %d, 失败 %d",
            detail_stats["detail_ok"],
            detail_stats["detail_error"],
        )
        logger.info("-" * 60)
        return {
            "ok": detail_stats["detail_error"] == 0,
            "total": 0,
            "inserted": 0,
            "skipped": 0,
            "error": 0,
            **detail_stats,
        }
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 计算每个任务的处理范围（按页划分）

    logger.info("步骤3: 计算每个任务的处理范围（按页划分）")
    task_ranges: List[Tuple[int, int]] = split_tasks(pages_to_process, thread_count, start_index=1)
    logger.info("  线程数: %d, 任务数: %d", thread_count, len(task_ranges))
    for i, (start_page, end_page) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: 页码 [%d, %d] (页数: %d)", i, start_page, end_page, end_page - start_page + 1)
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 根据任务范围处理任务（多线程）

    logger.info("步骤4: 根据任务范围处理任务（多线程）")
    remove_console_handlers(logger)
    results: List[Dict[str, int]] = []
    try:
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            futures: List[Future[Dict[str, int]]] = []
            for i, (start_page, end_page) in enumerate(task_ranges, 1):
                futures.append(
                    executor.submit(
                        task,
                        start_page,
                        end_page + 1,
                        i,
                        worker_config,
                        logger,
                        thread_count,
                    )
                )
            try:
                pending_futures = set(futures)
                while pending_futures:
                    done, pending_futures = wait(pending_futures, timeout=0.1, return_when=FIRST_COMPLETED)
                    for f in done:
                        try:
                            res = f.result()
                            if isinstance(res, dict):
                                results.append(res)
                        except Exception as exc:  # noqa: BLE001
                            logger.error("  线程执行异常: %s", exc, exc_info=True)
            except KeyboardInterrupt:
                logger.warning("  收到键盘中断，正在取消未完成任务")
                for fut in futures:
                    fut.cancel()
                raise
    finally:
        restore_handlers_from_config(logger, log_config)
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 汇总结果

    logger.info("步骤5: 汇总结果")
    total_inserted = sum(int(r.get("inserted", 0)) for r in results)
    total_skipped = sum(int(r.get("skipped", 0)) for r in results)
    total_error = sum(int(r.get("error", 0)) for r in results)
    total_processed = total_inserted + total_skipped + total_error
    detail_stats = {
        "detail_ok": sum(int(r.get("detail_ok", 0)) for r in results),
        "detail_error": sum(int(r.get("detail_error", 0)) for r in results),
    }
    logger.info(
        "  列表: 总处理数 %d, 新增 %d, 跳过 %d, 失败 %d",
        total_processed,
        total_inserted,
        total_skipped,
        total_error,
    )
    logger.info(
        "  详情: 成功 %d, 失败 %d",
        detail_stats["detail_ok"],
        detail_stats["detail_error"],
    )
    logger.info("-" * 60)

    # endregion

    return {
        "ok": total_error == 0 and detail_stats["detail_error"] == 0,
        "total": total_processed,
        "inserted": total_inserted,
        "skipped": total_skipped,
        "error": total_error,
        **detail_stats,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """上市药品 run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
