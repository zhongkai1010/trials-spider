"""CDE 文件完整性检查 run 模块

提供 run 入口及执行逻辑：
1. 加载配置；save_dir 不存在则创建目录
2. 从 save_dir + status_file 获取已检查状态（check: ['20260121', '20260123']）
3. 获取 save_dir 下所有日期子目录
4. 子目录与状态比对，已检查的目录过滤掉
5. 任务分配
6. 并发执行检查任务
7. 同步检查记录文件
8. 结果汇总
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from apps.cde.constants import CHECK_KEY, DATE_SUBDIR_PATTERN
from common.file import read_status_list, write_status_list
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run
from utils.config import load_check_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """文件完整性检查主流程

    执行流程：
    1. 加载配置；save_dir 不存在则创建目录
    2. 从 save_dir + status_file 获取已检查状态（check: 日期子目录名列表）
    3. 获取 save_dir 下所有日期子目录
    4. 子目录与状态比对，已检查的目录过滤掉
    5. 任务分配
    6. 并发执行检查任务
    7. 同步检查记录文件
    8. 结果汇总
    """
    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        check_config = load_check_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "checked": 0, "deleted": 0, "error": 0}

    save_dir_path = Path(check_config.save_dir)
    if not save_dir_path.exists():
        save_dir_path.mkdir(parents=True, exist_ok=True)
        logger.info("  检查目录不存在，已创建: %s", save_dir_path)
    else:
        logger.info("  检查目录: %s", save_dir_path)

    status_file_path = save_dir_path / check_config.status_file
    thread_count = check_config.thread_count
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 从检查记录文件获取已检查状态

    logger.info("步骤2: 从检查记录文件获取已检查状态")
    checked_dirs: Set[str] = set(read_status_list(status_file_path, CHECK_KEY, logger, "已检查子目录"))
    if checked_dirs:
        logger.info("  已检查的子目录（共 %d 个）: %s", len(checked_dirs), sorted(checked_dirs))
    else:
        logger.info("  已检查的子目录: 0 个")
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 获取检查目录下所有日期子目录

    logger.info("步骤3: 获取检查目录下所有日期子目录")
    subdirs = [d for d in save_dir_path.iterdir() if d.is_dir() and DATE_SUBDIR_PATTERN.match(d.name)]
    subdirs.sort(key=lambda x: x.name)
    if not subdirs:
        logger.info("  未找到日期子目录，跳过检查")
        return {"ok": True, "total": 0, "checked": 0, "deleted": 0, "error": 0}
    logger.info("  子目录（共 %d 个）: %s", len(subdirs), [d.name for d in subdirs])
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 子目录与状态比对，过滤已检查的目录

    logger.info("步骤4: 子目录与状态比对，过滤已检查的目录")
    subdirs_to_process = [d for d in subdirs if d.name not in checked_dirs]
    if not subdirs_to_process:
        logger.info("  所有子目录均已检查，跳过")
        return {"ok": True, "total": 0, "checked": 0, "deleted": 0, "error": 0}
    logger.info("  待检查子目录（共 %d 个）: %s", len(subdirs_to_process), [d.name for d in subdirs_to_process])
    logger.info("-" * 60)

    all_html_files: List[Path] = []
    for subdir in subdirs_to_process:
        all_html_files.extend(subdir.glob("*.html"))
    total_count = len(all_html_files)
    if total_count == 0:
        logger.info("  待检查子目录下无 HTML 文件，跳过")
        return {"ok": True, "total": 0, "checked": 0, "deleted": 0, "error": 0}

    # endregion

    # region 步骤5: 任务分配

    logger.info("步骤5: 任务分配")
    tasks_ranges = split_tasks(total_count, thread_count, start_index=0)
    logger.info("  线程数: %d", thread_count)
    logger.info("  任务数: %d", len(tasks_ranges))
    for i, (start, end) in enumerate(tasks_ranges, 1):
        logger.info("    任务 %d: start_index=%d, end_index=%d", i, start, end)
    logger.info("-" * 60)

    # endregion

    # region 步骤6: 并发执行检查任务

    logger.info("步骤6: 并发执行检查任务")
    remove_console_handlers(logger)
    total_checked = 0
    total_deleted = 0
    total_error = 0
    try:
        executor = ThreadPoolExecutor(max_workers=thread_count)
        task_args: List[Tuple] = [
            (all_html_files, start, end, i + 1, check_config, logger, i, save_dir_path)
            for i, (start, end) in enumerate(tasks_ranges)
        ]
        future_to_args = {executor.submit(task, *args): args for args in task_args}
        logger.info("  启动 %d 个并发任务", len(future_to_args))
        for future in as_completed(future_to_args):
            try:
                result: Dict[str, Any] = future.result()
                total_checked += int(result.get("checked", 0))
                total_deleted += int(result.get("deleted", 0))
                total_error += int(result.get("error", 0))
                logger.info(
                    "  任务完成: 检查=%d, 删除=%d, 失败=%d",
                    result.get("checked", 0),
                    result.get("deleted", 0),
                    result.get("error", 0),
                )
            except Exception as e:
                logger.error("  任务异常: %s", e, exc_info=True)
    finally:
        log_config = load_log_config(config, section)
        log_config.clear_all = False
        worker_log_filename = config.get(section, "log_filename", fallback=None)
        if worker_log_filename is not None:
            worker_log_filename = worker_log_filename.strip() or None
        if worker_log_filename is not None:
            log_config.log_filename = worker_log_filename
        restore_handlers_from_config(logger, log_config)
        executor.shutdown(wait=True)
    logger.info("-" * 60)

    # endregion

    # region 步骤7: 同步检查记录文件

    logger.info("步骤7: 同步检查记录文件")
    if subdirs_to_process:
        checked_dirs |= {d.name for d in subdirs_to_process}
        write_status_list(status_file_path, CHECK_KEY, list(checked_dirs), logger, "已检查子目录")
        logger.info("  已更新检查记录，新增子目录: %s", [d.name for d in subdirs_to_process])
    else:
        logger.info("  无新检查子目录，无需更新")
    logger.info("-" * 60)

    # endregion

    # region 步骤8: 结果汇总

    logger.info("步骤8: 结果汇总")
    logger.info("  检查文件数: %d", total_checked)
    logger.info("  删除不完整文件数: %d", total_deleted)
    logger.info("  错误数: %d", total_error)
    return {
        "ok": total_error == 0,
        "total": total_count,
        "checked": total_checked,
        "deleted": total_deleted,
        "error": total_error,
    }

    # endregion


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    return worker_run(section, config, run_func=_run, logger=logger)
