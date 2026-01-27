"""CDE 数据解析 run 模块

提供 run 入口及 ThreadPoolExecutor 并发逻辑：
1. 加载配置和初始化
2. 数据库初始化
3. 读取待解析文件（过滤已解析文件）
4. 任务分配
5. 并发执行解析任务
6. 将所有成功解析的文件名写入 .ignore 文件
7. 结果汇总和统计

该模块负责协调整个数据解析流程，包括配置加载、任务分配和结果统计。
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

from common.log import remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from constants import APP_NAME
from database.db import initialize_database_and_table
from utils.config import load_parser_config
from utils.file import get_html_files

from .task import task


def _run(logger: logging.Logger, config: ConfigParser) -> Dict[str, Any]:
    """CDE 数据解析主流程

    执行流程：
    1. 加载配置和初始化
    2. 数据库初始化
    3. 读取待解析文件（过滤已解析文件）
    4. 任务分配
    5. 并发执行解析任务
    6. 将所有成功解析的文件名写入 .ignore 文件
    7. 结果汇总和统计

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 步骤1: 加载配置和初始化
    logger.info("步骤1: 加载配置和初始化")

    parser_config = load_parser_config(config)
    parser_dir = parser_config.get("parser_dir")
    database_path = parser_config.get("database_path")
    delete_source_file = parser_config.get("delete_source_file", False)
    save_dir = parser_config.get("save_dir")
    ignore_file = parser_config.get("ignore_file")
    create_if_not_exists = parser_config.get("create_if_not_exists", True)
    use_wal_mode = parser_config.get("use_wal_mode", True)
    thread_count = parser_config.get("thread_count", 1)
    thread_count = int(thread_count) if thread_count else 1
    if thread_count < 1:
        thread_count = 1

    # 验证配置
    if parser_dir is None or database_path is None:
        logger.error("  解析目录或数据库路径不能为空")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    if delete_source_file and not (save_dir is not None and str(save_dir).strip()):
        logger.error("  删除前备份目录(save_dir)必填")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 处理备份目录
    if delete_source_file and save_dir:
        save_dir_str = str(Path(save_dir) / datetime.now().strftime("%Y%m%d"))
    else:
        save_dir_str = str(save_dir) if save_dir else None

    # 记录配置信息
    logger.info("  解析目录: %s", parser_dir)
    logger.info("  数据库路径: %s", database_path)
    logger.info("  解析后删除源文件: %s", delete_source_file)
    logger.info("  备份目录(save_dir): %s", save_dir_str or "(未设置)")
    logger.info("  忽略文件路径: %s", ignore_file)
    logger.info("  数据库不存在时创建: %s", create_if_not_exists)
    logger.info("  启用 WAL 模式: %s", use_wal_mode)
    logger.info("  并发线程数: %d", thread_count)
    logger.info("-" * 60)

    # 步骤2: 数据库初始化
    logger.info("步骤2: 数据库初始化")

    try:
        database_path_str = initialize_database_and_table(
            logger=logger,
            database_path=database_path,
            create_if_not_exists=create_if_not_exists,
            use_wal_mode=use_wal_mode,
            busy_timeout_ms=parser_config.get("busy_timeout_ms", 30000),
        )
        logger.info("  数据库初始化成功，路径=%s", database_path_str)
    except RuntimeError as exc:
        logger.error("  数据库初始化失败: %s", str(exc))
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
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
    html_files_result = get_html_files(parser_dir)
    if html_files_result is None:
        logger.error("  文件清单获取失败")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    all_html_files = list(html_files_result)
    html_files = [f for f in all_html_files if f.name not in ignored_files]
    total_files_all = len(all_html_files)
    total_count = len(html_files)
    
    skipped_count = total_files_all - total_count
    if skipped_count > 0:
        logger.info("  已跳过 %d 个已解析文件", skipped_count)

    if total_count == 0:
        logger.info("  没有需要处理的 HTML 文件")
    else:
        logger.info("  HTML 文件读取完成，待处理数量 = %d", total_count)
    logger.info("-" * 60)

    # 步骤4: 任务分配
    logger.info("步骤4: 任务分配")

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

    # 步骤5: 并发执行解析任务
    logger.info("步骤5: 并发执行解析任务")

    # 初始化成功解析的文件列表
    successful_files = []
    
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
                    i + 1,
                    database_path_str,
                    delete_source_file,
                    logger,
                    save_dir_str,
                    use_wal_mode,
                    parser_config.get("busy_timeout_ms", 30000),
                    i,
                )
                for i, (start, end) in enumerate(tasks_ranges)
            ]
            future_to_args = {executor.submit(task, *args): args for args in task_args}
            logger.info("  开始执行解析任务...")
            logger.info("  启动 %d 个并发任务", len(future_to_args))

            for future in as_completed(future_to_args):
                try:
                    res, files = future.result()
                    processed = res.get("processed", 0)
                    success = res.get("success", 0)
                    error = res.get("error", 0)
                    total_processed += processed
                    total_success += success
                    total_error += error
                    successful_files.extend(files)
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
        restore_handlers_from_config(logger, config, clear_all=False)
    logger.info("  解析任务完成，成功=%d，失败=%d", total_success, total_error)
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

    total_processed = total_success + total_error

    logger.info("  解析任务: 成功=%d，失败=%d", total_success, total_error)
    logger.info("  总处理数: %d", total_processed)
    logger.info(
        "  总成功率: %.2f%%",
        (total_success / total_processed * 100) if total_processed > 0 else 0,
    )

    return {
        "ok": True,
        "total": total_processed,
        "inserted": total_success,
        "skipped": skipped_count,
        "error": total_error,
    }


def run(
    logger: Any,
    config: ConfigParser,
) -> Dict[str, Any]:
    """CDE 数据解析 run 入口函数

    协调整个数据解析流程，包括：
    1. 记录任务开始日志
    2. 调用主流程执行解析任务
    3. 记录任务结束日志
    4. 返回执行结果

    Args:
        logger: 日志对象
        config: 配置对象

    Returns:
        包含执行结果统计的字典
    """
    # 获取任务名称
    task_name = config.get("parser", "name", fallback="数据解析")
    app_name = f"{APP_NAME}-{task_name}"

    # 记录任务开始日志
    logger.info(f"[{app_name}] 开始执行")
    logger.info("-" * 60)

    result = _run(logger, config)

    # 记录任务结束日志
    logger.info("-" * 60)
    logger.info(f"[{app_name}] 结束执行")

    return result
