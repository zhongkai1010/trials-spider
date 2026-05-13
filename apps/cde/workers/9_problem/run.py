"""NMPA 共性问题公示 run 模块。

步骤1: 加载配置和初始化
步骤2: 获取三个 tab 各自总页数并展开为 (tab, 页码) 任务序列
步骤3: 按任务序列下标划分各线程区间
步骤4: 多线程拉取 getCommonQuestionList 并写入 cde_problem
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
from utils.config import load_problem_config
from utils.page_problem import get_problem_tabs_pages

from .task import task


def _build_problem_work_plan(
    tab_pages: List[Tuple[str, int]],
    max_pages: int,
) -> List[Tuple[str, int]]:
    """将各 tab 的页数展开为顺序执行的 ``(tab_name, page_number)`` 列表（页码从 1 起）。"""
    plan: List[Tuple[str, int]] = []
    cap = max_pages if max_pages >= 0 else -1
    for tab_name, pages in tab_pages:
        n = pages if cap < 0 else min(pages, cap)
        for p in range(1, n + 1):
            plan.append((tab_name, p))
    return plan


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """共性问题抓取主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        worker_config = load_problem_config(config, logger)
    except Exception as exc:
        logger.error("  加载配置失败: %s", exc)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 1}

    target_url = (worker_config.target_url or "").strip()
    if not target_url:
        logger.warning("  target_url 未配置，跳过抓取")
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    log_config = load_log_config(config, section)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 获取各 tab 页数并展开任务序列

    logger.info("步骤2: 获取各 tab 页数并展开任务序列")
    tab_pages = get_problem_tabs_pages(
        browser_config=worker_config,
        target_url=target_url,
        logger=logger,
    )
    if not tab_pages:
        logger.info("  未获取到任何 tab 页数，本 worker 跳过")
        logger.info("-" * 60)
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    for tab_name, pn in tab_pages:
        logger.info("  tab「%s」接口总页数: %d", tab_name, pn)

    max_pages = int(getattr(worker_config, "max_pages", -1) or -1)
    work_plan = _build_problem_work_plan(tab_pages, max_pages)
    logger.info("  max_pages=%d，展开后总任务数（tab×页）: %d", max_pages, len(work_plan))
    if not work_plan:
        logger.info("  没有需要处理的任务，本 worker 跳过")
        logger.info("-" * 60)
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 计算每个任务的下标区间

    logger.info("步骤3: 计算每个任务的下标区间（闭区间，对应 work_plan 下标）")
    thread_count = max(1, int(getattr(worker_config, "thread_count", 5) or 5))
    total_tasks = len(work_plan)
    task_ranges: List[Tuple[int, int]] = split_tasks(total_tasks, thread_count, start_index=0)
    logger.info("  线程数: %d, 任务数: %d", thread_count, len(task_ranges))
    for i, (s, e) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: 下标 [%d, %d] (条数: %d)", i, s, e, e - s + 1)
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 根据任务范围处理任务（多线程）

    logger.info("步骤4: 根据任务范围处理任务（多线程）")
    remove_console_handlers(logger)
    results: List[Dict[str, int]] = []
    try:
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            futures: List[Future[Dict[str, int]]] = []
            for i, (s, e) in enumerate(task_ranges, 1):
                futures.append(
                    executor.submit(
                        task,
                        work_plan,
                        s,
                        e + 1,
                        i,
                        worker_config,
                        logger,
                    )
                )
            try:
                pending = set(futures)
                while pending:
                    done, pending = wait(pending, timeout=0.1, return_when=FIRST_COMPLETED)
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
    """共性问题 run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
