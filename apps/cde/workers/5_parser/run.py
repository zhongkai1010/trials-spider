"""CDE 数据解析 run 模块

提供 run 入口及 ThreadPoolExecutor 并发逻辑：
1. 加载配置和初始化
2. 当 last_updated_count=0 时，解析 download_dir 下所有 HTML 文件
3. 任务分配
4. 并发执行解析任务
5. 结果汇总和统计

该模块负责协调整个数据解析流程，包括配置加载、任务分配和结果统计。
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from apps.cde.constants import LAST_UPDATED_COUNT_KEY
from common.file import get_html_files, read_status_value
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run
from utils.config import load_parser_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CDE 数据解析主流程

    执行流程：
    1. 加载配置和初始化
    2. 当 last_updated_count=0 时，解析 download_dir 下所有 HTML 文件
    3. 任务分配
    4. 并发执行解析任务
    5. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象
        section: 配置节点名称

    Returns:
        包含执行结果统计的字典
    """
    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")

    try:
        parser_config = load_parser_config(config, logger)

    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # endregion

    # region 步骤2: 仅当 last_updated_count=0 时解析 download_dir 下所有 HTML

    logger.info("步骤2: 读取下载目录状态，仅当 last_updated_count=0 时解析")

    status_file_path = Path(parser_config.download_dir) / parser_config.status_file
    last_updated_count = read_status_value(
        status_file_path,
        LAST_UPDATED_COUNT_KEY,
        logger,
        "最后更新的记录个数",
    )

    if last_updated_count is None:
        logger.info("  last_updated_count 缺失，跳过本 worker")
        logger.info("-" * 60)
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    if last_updated_count != 0:
        logger.info("  last_updated_count = %s（仅当 = 0 时执行解析），跳过本 worker", last_updated_count)
        logger.info("-" * 60)
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("  last_updated_count = 0，将解析 download_dir 下全部 HTML 文件")
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 任务分配

    logger.info("步骤3: 任务分配")

    html_files = get_html_files(Path(parser_config.download_dir)) or []
    total_count = len(html_files)

    thread_count = parser_config.thread_count
    file_list_str = [str(f) for f in html_files]
    tasks_ranges = []
    if total_count > 0:
        tasks_ranges = split_tasks(total_count, thread_count, start_index=0)
        logger.info("  线程数: %d", thread_count)
        logger.info("  任务数: %d", len(tasks_ranges))
        logger.info("  任务分配:")
        for i, (start, end) in enumerate(tasks_ranges, 1):
            logger.info("    任务 %d: start_index=%d, end_index=%d", i, start, end)
    else:
        logger.info("  待处理数=0，跳过分解")
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 并发执行解析任务

    logger.info("步骤4: 并发执行解析任务")

    remove_console_handlers(logger)
    executor = None
    total_processed = 0
    total_success = 0
    total_error = 0

    try:
        if total_count == 0:
            logger.info("  跳过并发执行")
        else:
            executor = ThreadPoolExecutor(max_workers=thread_count)
            task_args: List[Tuple] = [
                (
                    file_list_str,
                    start,
                    end,
                    i,
                    i + 1,
                    parser_config,
                    logger,
                )
                for i, (start, end) in enumerate(tasks_ranges)
            ]
            future_to_args = {executor.submit(task, *args): args for args in task_args}
            logger.info("  开始执行解析任务...")
            logger.info("  启动 %d 个并发任务", len(future_to_args))

            for future in as_completed(future_to_args):
                try:
                    res, _ = future.result()
                    processed = res.get("processed", 0)
                    success = res.get("success", 0)
                    error = res.get("error", 0)
                    total_processed += processed
                    total_success += success
                    total_error += error
                    logger.info(
                        "  任务执行完成: 处理=%d, 成功=%d, 失败=%d",
                        processed,
                        success,
                        error,
                    )
                except Exception as e:
                    logger.error("  任务异常: %s", e, exc_info=True)
    except KeyboardInterrupt:
        logger.warning("\n" + "-" * 60)
        logger.warning("  收到中断信号（Ctrl+C）")
        logger.warning("-" * 60)
        if executor:
            executor.shutdown(wait=False)
        raise
    except Exception as e:
        logger.error("  解析任务失败: %s", e, exc_info=True)
    finally:
        if executor:
            try:
                executor.shutdown(wait=True)
            except Exception:
                pass
        # 恢复控制台 / 文件 handler 时，继续使用当前节点里的 log_filename
        log_config = load_log_config(config, section)
        log_config.clear_all = False
        worker_log_filename = config.get(section, "log_filename", fallback=None)
        if worker_log_filename is not None:
            worker_log_filename = worker_log_filename.strip() or None
        if worker_log_filename is not None:
            log_config.log_filename = worker_log_filename
        restore_handlers_from_config(logger, log_config)
    logger.info("  解析任务完成，成功=%d，失败=%d", total_success, total_error)
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 结果汇总和统计

    logger.info("步骤5: 结果汇总和统计")

    total_processed = total_success + total_error
    logger.info("  解析任务: 成功=%d，失败=%d", total_success, total_error)
    logger.info("  总处理数: %d", total_processed)
    logger.info(
        "  总成功率: %.2f%%",
        (total_success / total_processed * 100) if total_processed > 0 else 0,
    )

    # endregion

    return {
        "ok": True,
        "total": total_processed,
        "inserted": total_success,
        "skipped": 0,
        "error": total_error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    return worker_run(section, config, run_func=_run, logger=logger)
