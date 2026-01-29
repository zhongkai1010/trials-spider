"""CFDI 数据解析 run 模块

提供 run 入口及执行逻辑：
1. 加载配置和初始化
2. 数据库初始化
3. 读取待解析文件
4. 分解任务
5. 并发执行解析任务
6. 将所有成功解析的文件名写入 .ignore 文件
7. 结果汇总和统计
"""

import logging
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict

from common.log import remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks

from constants import APP_NAME
from database.db import initialize_database_and_table
from utils.config import load_parser_config

from .task import task


def _run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 数据解析主流程

    执行流程：
    1. 加载配置和初始化
    2. 数据库初始化（如果 init_database=True）
    3. 读取待解析文件
    4. 分解任务
    5. 并发执行解析任务
    6. 将所有成功解析的文件名写入 .ignore 文件
    7. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    parser_config = load_parser_config(config, config_path)
    html_dir = parser_config.get("html_dir")
    database_path = parser_config.get("database_path")
    ignore_file = parser_config.get("ignore_file")
    use_wal_mode = parser_config.get("use_wal_mode", True)

    raw_count = parser_config.get("thread_count")
    if raw_count is None:
        thread_count = os.cpu_count() or 4
    else:
        thread_count = int(raw_count)
    if thread_count < 1:
        thread_count = 1

    # 验证配置
    if html_dir is None or database_path is None:
        logger.error("  HTML目录或数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 记录配置信息
    logger.info("  HTML目录: %s", html_dir)
    logger.info("  数据库路径: %s", database_path)
    logger.info("  启用 WAL 模式: %s", use_wal_mode)
    logger.info("  并发线程数: %d", thread_count)
    logger.info("-" * 60)

    # 步骤2: 数据库初始化（如果需要）
    logger.info("步骤2: 数据库初始化")
    if init_database:
        try:
            database_path_str = initialize_database_and_table(
                logger=logger,
                database_path=database_path,
                create_if_not_exists=True,
                use_wal_mode=bool(use_wal_mode) if use_wal_mode is not None else True,
                busy_timeout_ms=parser_config.get("busy_timeout_ms", 30000),
            )
            logger.info("  数据库初始化成功，路径=%s", database_path_str)
        except RuntimeError as exc:
            logger.error("  数据库初始化失败: %s", str(exc))
            return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    else:
        database_path_str = str(database_path)
        logger.info("  跳过数据库初始化")
    logger.info("-" * 60)

    # 步骤3: 读取待解析文件
    logger.info("步骤3: 读取待解析文件")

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

    # 步骤4: 分解任务
    logger.info("步骤4: 分解任务")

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

    # 步骤5: 并发执行解析任务
    logger.info("步骤5: 并发执行解析任务")

    # 初始化成功解析的文件列表
    successful_files = []

    try:
        if total_count == 0:
            logger.info("  跳过并发执行")
        else:
            remove_console_handlers(logger)
            use_wal = bool(use_wal_mode) if use_wal_mode is not None else True
            busy_timeout_ms = parser_config.get("busy_timeout_ms", 30000)
            executor = ThreadPoolExecutor(max_workers=thread_count)
            try:
                futures = {
                    executor.submit(
                        task,
                        registration_numbers[s : e + 1],
                        html_dir,
                        database_path_str,
                        use_wal,
                        busy_timeout_ms,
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
        # 恢复控制台 / 文件 handler 时，继续使用 parser 节点里的 log_filename
        worker_log_filename = config.get("parser", "log_filename", fallback=None)
        if worker_log_filename is not None:
            worker_log_filename = worker_log_filename.strip() or None
        restore_handlers_from_config(
            logger,
            config,
            clear_all=False,
            log_filename_override=worker_log_filename,
        )
    logger.info("-" * 60)

    # 步骤6: 将所有成功解析的文件名写入 .ignore 文件
    logger.info("步骤6: 将所有成功解析的文件名写入 .ignore 文件")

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

    # 步骤7: 结果汇总和统计
    logger.info("步骤7: 结果汇总和统计")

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


def run(logger: logging.Logger, config: ConfigParser, init_database: bool = True) -> Dict[str, Any]:
    """CFDI 数据解析 run 入口函数

    协调整个数据解析流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行解析任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        logger: 日志对象
        config: 配置对象
        init_database: 是否初始化数据库，默认为 True

    Returns:
        包含执行结果统计的字典
    """
    # 获取任务名称
    task_name = config.get("parser", "name", fallback="数据解析")
    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    result = _run(logger, config, init_database)

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result
