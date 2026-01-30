"""CFDI 数据解析 run 模块

提供 run 入口及执行逻辑（由 common.worker.worker_run 统一调度）：
1. 加载配置和初始化
2. 读取待解析文件
3. 分解任务
4. 并发执行解析任务
5. 将所有成功解析的文件名写入 .ignore 文件
6. 结果汇总和统计
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, Optional

from common.database import database_config_from_config
from common.log import get_log_config_from_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run
from utils.config import load_parser_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """CFDI 数据解析主流程。数据库可由 main 中 run_with_database 预先初始化。"""
    # region 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    parser_config = load_parser_config(config, config_path, logger)
    database_config = database_config_from_config(config)
    html_dir = parser_config.html_dir
    ignore_file = parser_config.ignore_file
    thread_count = parser_config.thread_count

    if html_dir is None:
        logger.error("  HTML目录不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)
    # endregion

    # region 步骤2: 读取待解析文件
    logger.info("步骤2: 读取待解析文件")

    # 读取已解析文件列表（从 .ignore 文件）
    ignored_files = set()
    if ignore_file and ignore_file.exists():
        try:
            with open(ignore_file, "r", encoding="utf-8") as f:
                ignored_files = {line.strip() for line in f if line.strip()}
            logger.info("  已读取忽略文件，跳过 %d 个已解析文件", len(ignored_files))
        except OSError as e:
            logger.warning("  读取忽略文件失败: %s", e)
    elif ignore_file:
        logger.info("  忽略文件不存在，将创建: %s", ignore_file)

    # 获取所有 HTML 文件并过滤已解析的文件
    all_html_files = list(html_dir.glob("*.html"))
    html_files = [f for f in all_html_files if f.name not in ignored_files]
    registration_numbers = [f.stem for f in html_files]
    total_count = len(registration_numbers)

    skipped_count = len(all_html_files) - total_count
    if skipped_count > 0:
        logger.info("  已跳过 %d 个已解析文件", skipped_count)

    parser_success = 0
    parser_error = 0

    if total_count == 0:
        logger.info("  没有需要处理的 HTML 文件")
    else:
        logger.info("  HTML 文件读取完成，备案号数量 = %d", total_count)
    logger.info("-" * 60)
    # endregion

    # region 步骤3: 分解任务
    logger.info("步骤3: 分解任务")

    task_ranges = []
    if total_count > 0:
        task_ranges = split_tasks(total_count, thread_count, start_index=0)
        logger.info("  线程数: %d", thread_count)
        logger.info("  任务数: %d", len(task_ranges))
        logger.info("  任务分配:")
        for i, (s, e) in enumerate(task_ranges, 1):
            logger.info("    任务 %d: start_index=%d, end_index=%d", i, s, e)
    else:
        logger.info("  待处理数=0，跳过分解")
    logger.info("-" * 60)
    # endregion

    # region 步骤4: 并发执行解析任务
    logger.info("步骤4: 并发执行解析任务")

    # 初始化成功解析的文件列表
    successful_files = []

    try:
        if total_count == 0:
            logger.info("  跳过并发执行")
        else:
            remove_console_handlers(logger)
            executor = ThreadPoolExecutor(max_workers=thread_count)
            try:
                futures = {
                    executor.submit(
                        task,
                        registration_numbers[s : e + 1],
                        html_dir,
                        database_config,
                        logger,
                        i,
                    ): (s, e)
                    for i, (s, e) in enumerate(task_ranges, 1)
                }
                # 收集成功解析的文件名
                for future in as_completed(futures):
                    s, e, files = future.result()
                    parser_success += s
                    parser_error += e
                    successful_files.extend(files)
            except KeyboardInterrupt:
                logger.warning("\n" + "-" * 60)
                logger.warning("  收到中断信号（Ctrl+C）")
                logger.warning("-" * 60)
                executor.shutdown(wait=False)
                raise
            finally:
                executor.shutdown(wait=True)
        logger.info("  解析任务完成，成功=%d，失败=%d", parser_success, parser_error)
    except Exception as e:
        logger.error("  解析任务失败: %s", e, exc_info=True)

    finally:
        worker_log_filename = (parser_config.log_filename or "").strip() or None
        log_config = get_log_config_from_config(config, section=section)
        if worker_log_filename is not None:
            log_config = replace(log_config, log_filename=worker_log_filename)
        log_config = replace(log_config, clear_all=False)
        restore_handlers_from_config(logger, log_config)
    logger.info("-" * 60)
    # endregion

    # region 步骤5: 将所有成功解析的文件名写入 .ignore 文件
    logger.info("步骤5: 将所有成功解析的文件名写入 .ignore 文件")

    if ignore_file and successful_files:
        try:
            # 读取现有的忽略文件内容（避免重复）
            existing_ignored = set()
            if ignore_file.exists():
                with open(ignore_file, "r", encoding="utf-8") as f:
                    existing_ignored = {line.strip() for line in f if line.strip()}

            # 合并新的成功文件
            existing_ignored.update(successful_files)

            # 写入忽略文件
            ignore_file.parent.mkdir(parents=True, exist_ok=True)
            with open(ignore_file, "w", encoding="utf-8") as f:
                for filename in sorted(existing_ignored):
                    f.write(f"{filename}\n")

            logger.info("  已更新忽略文件，新增 %d 个文件", len(successful_files))
        except OSError as e:
            logger.warning("  写入忽略文件失败: %s", e)
    elif ignore_file:
        logger.info("  没有成功解析的文件，跳过写入忽略文件")
    else:
        logger.info("  忽略文件未配置，跳过写入")
    logger.info("-" * 60)
    # endregion

    # region 步骤6: 结果汇总和统计
    logger.info("步骤6: 结果汇总和统计")

    total_processed = parser_success + parser_error

    logger.info("  解析任务: 成功=%d，失败=%d", parser_success, parser_error)
    logger.info("  总处理数: %d", total_processed)
    logger.info(
        "  总成功率: %.2f%%",
        (parser_success / total_processed * 100) if total_processed > 0 else 0,
    )

    return {
        "ok": True,
        "total": total_processed,
        "inserted": parser_success,
        "skipped": 0,
        "error": parser_error,
    }
    # endregion


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """CFDI 数据解析 run 入口，供 worker_mian_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
