"""NMPA 受理品种目录抓取 run 模块。

步骤1: 加载配置和初始化
步骤2: 获取总页数
步骤3: 计算每个任务的处理范围
步骤4: 根据任务范围处理任务（多线程，调用 task.py）
步骤5: 汇总结果

数据库由 main 中 run_with_database 初始化。
"""

import logging
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from configparser import ConfigParser
from typing import Any, Dict, List, Optional, Tuple

from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run
from utils.config import load_accept_config
from utils.page_accepted import get_accepted_total_count

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """受理品种目录抓取主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        accept_config = load_accept_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    target_url = (accept_config.target_url or "").strip()
    if not target_url:
        logger.warning("  target_url 未配置，跳过抓取")
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    log_config = load_log_config(config, section)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 获取总页数

    logger.info("步骤2: 获取总页数")
    total_pages = get_accepted_total_count(
        browser_config=accept_config,
        target_url=target_url,
        year_range=accept_config.year_range or "",
        logger=logger,
    )
    max_pages = getattr(accept_config, "max_pages", -1)
    pages_to_process = total_pages if max_pages == -1 else min(max_pages, total_pages)
    logger.info("  总页数: %d, 实际处理页数: %d", total_pages, pages_to_process)
    if pages_to_process <= 0:
        logger.info("  没有需要处理的记录，本 worker 跳过")
        logger.info("-" * 60)
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 计算每个任务的处理范围（按页划分）

    logger.info("步骤3: 计算每个任务的处理范围（按页划分）")
    # 原逻辑（按总页数自动分片）已注释，改为按图片进度写死的未完成范围
    thread_count = max(1, int(getattr(accept_config, "thread_count", 5) or 5))
    task_ranges: List[Tuple[int, int]] = split_tasks(pages_to_process, thread_count, start_index=1)
    # 未完成范围规则：新起始 = 原起始 + 已完成数，结束值不变（与图片中 [页Start-End) 对应）
    # task_ranges: List[Tuple[int, int]] = [
    #     (1309, 1579),  # 线程1: [1-1579) 已完成 1199
    #     (2819, 3157),  # 线程2: [1579-3157) 已完成 1140
    #     (4335, 4735),  # 线程3: [3157-4735) 已完成 1082
    #     (5863, 6313),  # 线程4: [4735-6313) 已完成 1034
    #     (7383, 7891),  # 线程5: [6313-7891) 已完成 980
    #     (8924, 9469),  # 线程6: [7891-9469) 已完成 945
    #     (10460, 11047),  # 线程7: [9469-11047) 已完成 907
    #     (12014, 12624),  # 线程8: [11047-12624) 已完成 885
    #     (13501, 14201),  # 线程9: [12624-14201) 已完成 853
    #     (15104, 15778),  # 线程10: [14201-15778) 已完成 825
    # ]
    thread_count = len(task_ranges)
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
                        accept_config,
                        logger,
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
                    except Exception as e:  # noqa: BLE001
                        logger.error("  线程执行异常: %s", e, exc_info=True)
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
    logger.info(
        "  总处理数: %d, 新增: %d, 跳过: %d, 失败: %d",
        total_processed,
        total_inserted,
        total_skipped,
        total_error,
    )
    logger.info("-" * 60)

    # endregion

    return {
        "ok": total_error == 0,
        "total": total_processed,
        "inserted": total_inserted,
        "skipped": total_skipped,
        "error": total_error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """受理品种目录抓取 run 入口，供 worker_mian_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
