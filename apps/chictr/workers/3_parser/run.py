"""ChiCTR 详情页解析 run 模块。

职责：
1. 加载配置和初始化
2. 根据配置读取下载目录所有 html 文件，打印文件总数
3. 根据配置线程数和文件总数，进行任务范围分配
4. 开启多线程池执行任务
5. 汇总结果
"""

import logging
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from configparser import ConfigParser
from multiprocessing import cpu_count
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from apps.chictr.utils.config import load_parser_config
from common.file import get_html_files
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run

from .task import task


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, bool | int]:
    """ChiCTR 详情页解析主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        parser_config = load_parser_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    download_dir = Path(parser_config.download_dir or "").resolve()
    if not download_dir.as_posix().strip():
        logger.error("  下载目录未配置或为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if not download_dir.exists() or not download_dir.is_dir():
        logger.error("  下载目录不存在或不是目录: %s", download_dir)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("  下载目录: %s", download_dir)
    log_config = load_log_config(config, section, log_filename=parser_config.log_filename)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 根据配置读取下载目录所有 html 文件，打印文件总数

    logger.info("步骤2: 根据配置读取下载目录所有 html 文件")
    file_list = get_html_files(download_dir)
    if not file_list:
        logger.info("  没有需要解析的 html 文件")
        logger.info("-" * 60)
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    file_list = sorted(file_list, key=lambda p: p.name)
    total_files = len(file_list)
    logger.info("  文件总数: %d", total_files)
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 根据配置线程数和文件总数，进行任务范围分配

    logger.info("步骤3: 根据线程数和文件总数进行任务范围分配")
    thread_count = getattr(parser_config, "thread_count", None)
    if thread_count is None:
        thread_count = cpu_count() or 1
        logger.info("  线程数: 自动 = %d", thread_count)
    else:
        thread_count = max(1, int(thread_count))
        logger.info("  线程数: %d", thread_count)

    task_ranges: List[Tuple[int, int]] = split_tasks(total_files, thread_count, start_index=0)
    logger.info("  任务数: %d", len(task_ranges))
    logger.info("  任务范围分配如下 (索引为 [start, end]，闭区间):")
    for i, (start_idx, end_idx) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: [%d, %d] (条数: %d)", i, start_idx, end_idx, end_idx - start_idx + 1)

    logger.info("-" * 60)

    # endregion

    # region 步骤4: 开启多线程池执行任务

    logger.info("步骤4: 开启多线程池执行解析任务")
    remove_console_handlers(logger)

    results: List[Dict[str, int]] = []
    futures: List[Future[Dict[str, int]]] = []

    try:
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            for i, (start_idx, end_idx) in enumerate(task_ranges, 1):
                futures.append(
                    executor.submit(
                        task,
                        start_idx,
                        end_idx,
                        i,
                        parser_config,
                        logger,
                        file_list,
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
                    except Exception as e:
                        logger.error("  线程执行异常: %s", e, exc_info=True)
    finally:
        restore_handlers_from_config(logger, log_config)

    logger.info("-" * 60)

    # endregion

    # region 步骤5: 汇总结果

    logger.info("步骤5: 结果汇总和统计")
    total_processed = sum(int(r.get("total_processed", 0)) for r in results)
    total_success = sum(int(r.get("success", 0)) for r in results)
    total_error = sum(int(r.get("error", 0)) for r in results)

    logger.info("  总处理数: %d", total_processed)
    logger.info("  成功数: %d", total_success)
    logger.info("  错误数: %d", total_error)
    if total_processed > 0:
        success_rate = (total_success / total_processed) * 100
        logger.info("  成功率: %.2f%%", success_rate)

    logger.info("-" * 60)

    # endregion

    return {
        "ok": total_error == 0,
        "total": total_processed,
        "inserted": total_success,
        "skipped": 0,
        "error": total_error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, bool | int]:
    """ChiCTR 详情页解析 run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
