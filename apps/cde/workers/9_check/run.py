"""CDE 文件完整性检查 run 模块

提供 run 入口及执行逻辑：
1. 加载配置（比较目录）
2. 扫描子目录并收集所有 HTML 文件
3. 读取检查记录文件并过滤已检查的文件
4. 过滤大于最大文件大小的文件
5. 任务分配
6. 并发执行检查任务（每个线程独立进度条）
7. 同步检查记录文件
8. 结果汇总
"""

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from common.log import remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from constants import APP_NAME

from utils.config import load_check_config

from .task import task

_DATE_SUBDIR_PATTERN = re.compile(r"^\d{8}$")


def _load_checked_set(path: Path) -> Set[str]:
    """从 JSON 文件加载已检查的文件路径集合（相对路径）。

    Args:
        path: JSON 文件路径

    Returns:
        已检查的文件相对路径集合
    """
    if not path.exists():
        return set()
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return set(data.get("files", []))
    except (OSError, json.JSONDecodeError):
        return set()


def _save_checked_set(path: Path, checked_set: Set[str]) -> None:
    """将已检查的文件路径集合写回 JSON 文件，保留原有其他字段。

    Args:
        path: JSON 文件路径
        checked_set: 已检查的文件相对路径集合
    """
    # 先读取原有数据（如果存在），保留其他字段
    existing_data = {}
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                existing_data = json.load(f)
        except (OSError, json.JSONDecodeError):
            # 如果读取失败，使用空字典
            existing_data = {}

    # 更新 files 字段，保留其他字段
    existing_data["files"] = sorted(checked_set)

    # 确保目录存在
    path.parent.mkdir(parents=True, exist_ok=True)

    # 写回文件
    with open(path, "w", encoding="utf-8") as f:
        json.dump(
            existing_data,
            f,
            ensure_ascii=False,
            indent=2,
        )


def _run(logger: logging.Logger, config: ConfigParser) -> Dict[str, Any]:
    """文件完整性检查主流程

    执行流程：
    1. 加载配置（[check].compare_dir、check_record_file）
    2. 扫描子目录并收集所有 HTML 文件
    3. 读取检查记录文件并过滤已检查的文件
    4. 过滤大于最大文件大小的文件
    5. 任务分配
    6. 并发执行检查任务（每个线程独立进度条）
    7. 同步检查记录文件
    8. 结果汇总
    """
    logger.info("步骤1: 加载配置和初始化")

    cfg = load_check_config(config)
    compare_dir_str = cfg.get("compare_dir", "").strip()
    thread_count = cfg.get("thread_count", 10)
    check_record_file_str = cfg.get("check_record_file", "").strip()
    max_file_size = cfg.get("max_file_size", -1)

    if not compare_dir_str:
        logger.error("  [check] 比较目录 compare_dir 未配置")
        return {"ok": False, "total": 0, "checked": 0, "deleted": 0, "error": 0}

    # 解析 compare_dir 路径（支持相对路径和绝对路径）
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    compare_dir = Path(compare_dir_str)
    if not compare_dir.is_absolute():
        compare_dir = (config_path.parent / compare_dir_str).resolve()
    else:
        compare_dir = compare_dir.resolve()

    # 解析 check_record_file 路径（相对于 compare_dir）
    check_record_path = None
    if check_record_file_str:
        check_record_path = Path(check_record_file_str)
        if not check_record_path.is_absolute():
            check_record_path = compare_dir / check_record_file_str
        else:
            check_record_path = check_record_path.resolve()

    logger.info("  比较目录: %s", compare_dir)
    logger.info("  并发线程数: %d", thread_count)
    if max_file_size == -1:
        logger.info("  最大文件大小: 无限制（不进行文件大小过滤）")
    else:
        logger.info("  最大文件大小: %d 字节 (%.2f KB)", max_file_size, max_file_size / 1024)
    if check_record_path:
        logger.info("  检查记录文件: %s", check_record_path)
    else:
        logger.info("  检查记录文件: 未配置（禁用跳过）")
    logger.info("-" * 60)

    logger.info("步骤2: 扫描子目录并收集所有 HTML 文件")

    if not compare_dir.is_dir():
        logger.error("  比较目录不存在或不是目录: %s", compare_dir)
        return {"ok": False, "total": 0, "checked": 0, "deleted": 0, "error": 0}

    # 扫描所有日期子目录
    subdirs = [d for d in compare_dir.iterdir() if d.is_dir() and _DATE_SUBDIR_PATTERN.match(d.name)]
    subdirs.sort(key=lambda x: x.name)

    if not subdirs:
        logger.info("  未找到日期子目录，跳过检查")
        return {"ok": True, "total": 0, "checked": 0, "deleted": 0, "error": 0}

    logger.info("  比较目录下的子目录（共 %d 个）:", len(subdirs))
    for subdir in subdirs:
        logger.info("    - %s", subdir.name)
    
    # 收集所有 HTML 文件并统计总数
    all_html_files: List[Path] = []
    for subdir in subdirs:
        all_html_files.extend(subdir.glob("*.html"))
    
    total_html_files = len(all_html_files)
    logger.info("  扫描到的 HTML 文件总数: %d", total_html_files)
    logger.info("-" * 60)

    logger.info("步骤3: 读取检查记录文件并过滤已检查的文件")
    # 读取检查记录文件
    checked_set: Set[str] = set()
    if check_record_path:
        checked_set = _load_checked_set(check_record_path)
        if checked_set:
            logger.info("  已检查的文件记录（共 %d 个）", len(checked_set))
        else:
            logger.info("  已检查的文件记录: 0 个")
    else:
        logger.info("  检查记录文件未配置，跳过过滤")

    # 过滤已检查的文件（使用相对路径进行比较）
    skipped_by_record = 0
    if check_record_path and checked_set:
        html_files_after_record_filter: List[Path] = []
        for html_file in all_html_files:
            # 计算相对于 compare_dir 的相对路径
            try:
                rel_path = html_file.relative_to(compare_dir)
                rel_path_str = str(rel_path).replace("\\", "/")  # 统一使用正斜杠
                if rel_path_str not in checked_set:
                    html_files_after_record_filter.append(html_file)
            except ValueError:
                # 如果文件不在 compare_dir 下，仍然需要检查
                html_files_after_record_filter.append(html_file)
        skipped_by_record = total_html_files - len(html_files_after_record_filter)
        all_html_files = html_files_after_record_filter
        remaining_after_record = len(all_html_files)
        logger.info("  过滤已检查的文件: %d 个", skipped_by_record)
        logger.info("  剩余待检查文件: %d 个（总数 %d - 已检查 %d）", remaining_after_record, total_html_files, skipped_by_record)
    else:
        remaining_after_record = total_html_files
        logger.info("  未进行过滤，剩余待检查文件: %d 个", remaining_after_record)
    logger.info("-" * 60)

    logger.info("步骤4: 只检查小于等于最大文件大小的文件")
    # 如果 max_file_size 为 -1，跳过文件大小过滤
    html_files_to_check: List[Path] = []
    skipped_by_size = 0
    size_filter_errors = 0
    
    if max_file_size == -1:
        # 不进行文件大小过滤，检查所有文件
        html_files_to_check = all_html_files
        logger.info("  文件大小过滤已禁用（max_file_size = -1），检查所有文件")
    else:
        # 只检查小于等于最大文件大小的文件
        for html_file in all_html_files:
            try:
                file_size = html_file.stat().st_size
                if file_size <= max_file_size:
                    html_files_to_check.append(html_file)
                else:
                    skipped_by_size += 1
                    logger.debug("  跳过过大文件: %s (大小: %d 字节, %.2f KB)", html_file, file_size, file_size / 1024)
            except OSError as e:
                # 如果无法获取文件大小，记录为错误，但仍然需要检查
                size_filter_errors += 1
                logger.warning("  无法获取文件大小: %s, 错误: %s", html_file, e)
                html_files_to_check.append(html_file)
        
        remaining_after_size = len(html_files_to_check)
        if skipped_by_size > 0:
            logger.info("  跳过过大文件: %d 个（大于 %d 字节，%.2f KB）", skipped_by_size, max_file_size, max_file_size / 1024)
            logger.info("  剩余待检查文件: %d 个（步骤3剩余 %d - 过大文件 %d）", remaining_after_size, remaining_after_record, skipped_by_size)
        else:
            logger.info("  所有文件均小于等于 %d 字节（%.2f KB），剩余待检查文件: %d 个", max_file_size, max_file_size / 1024, remaining_after_size)
        if size_filter_errors > 0:
            logger.warning("  文件大小检查错误数: %d", size_filter_errors)
    
    all_html_files = html_files_to_check
    remaining_after_size = len(all_html_files)
    logger.info("-" * 60)

    total_count = len(all_html_files)
    
    if total_count == 0:
        logger.info("  没有需要检查的 HTML 文件")
        return {
            "ok": True,
            "total": 0,
            "checked": 0,
            "deleted": 0,
            "error": size_filter_errors,
            "skipped_by_size": skipped_by_size,
        }

    logger.info("步骤5: 任务分配")
    # 分配任务范围
    tasks_ranges = split_tasks(total_count, thread_count, start_index=0)
    logger.info("  线程数: %d", thread_count)
    logger.info("  任务数: %d", len(tasks_ranges))
    logger.info("  任务分配:")
    for i, (start, end) in enumerate(tasks_ranges, 1):
        logger.info("    任务 %d: start_index=%d, end_index=%d", i, start, end)
    logger.info("-" * 60)

    logger.info("步骤6: 并发执行检查任务")
    
    # 移除控制台处理器，避免日志干扰进度条显示
    remove_console_handlers(logger)
    
    total_checked = 0
    total_deleted = 0
    total_error = size_filter_errors  # 包含文件大小检查的错误
    newly_checked_files: Set[str] = set()

    try:
        executor = ThreadPoolExecutor(max_workers=thread_count)
        task_args: List[Tuple] = [
            (
                all_html_files,
                start,
                end,
                i + 1,
                logger,
                i,
                compare_dir,  # 传递 compare_dir 用于计算相对路径
            )
            for i, (start, end) in enumerate(tasks_ranges)
        ]
        future_to_args = {executor.submit(task, *args): args for args in task_args}
        logger.info("  开始执行检查任务...")
        logger.info("  启动 %d 个并发任务", len(future_to_args))

        for future in as_completed(future_to_args):
            try:
                result: Dict[str, Any] = future.result()
                checked = int(result.get("checked", 0))
                deleted = int(result.get("deleted", 0))
                error = int(result.get("error", 0))
                checked_files: Set[str] = result.get("checked_files", set())
                total_checked += checked
                total_deleted += deleted
                total_error += error
                newly_checked_files.update(checked_files)
                logger.info(
                    "  任务执行完成: 检查=%d, 删除=%d, 失败=%d",
                    checked,
                    deleted,
                    error,
                )
            except Exception as e:
                logger.error("  任务异常: %s", e, exc_info=True)
    finally:
        # 恢复控制台 / 文件 handler 时，继续使用 check 节点里的 log_filename
        worker_log_filename = config.get("check", "log_filename", fallback=None)
        if worker_log_filename is not None:
            worker_log_filename = worker_log_filename.strip() or None
        restore_handlers_from_config(
            logger,
            config,
            clear_all=False,
            log_filename_override=worker_log_filename,
        )
        executor.shutdown(wait=True)

    logger.info("-" * 60)

    logger.info("步骤7: 同步检查记录文件")
    if check_record_path and newly_checked_files:
        # 合并新检查的文件到已检查集合
        checked_set.update(newly_checked_files)
        _save_checked_set(check_record_path, checked_set)
        logger.info("  已更新检查记录文件，新增 %d 个文件", len(newly_checked_files))
    elif check_record_path:
        logger.info("  没有新检查的文件，无需更新记录")
    else:
        logger.info("  检查记录文件未配置，跳过同步")
    logger.info("-" * 60)

    logger.info("步骤8: 结果汇总")
    logger.info("  检查文件数: %d", total_checked)
    logger.info("  删除不完整文件数: %d", total_deleted)
    logger.info("  跳过过大文件数: %d", skipped_by_size)
    logger.info("  错误数: %d", total_error)

    return {
        "ok": total_error == 0,
        "total": total_count,
        "checked": total_checked,
        "deleted": total_deleted,
        "error": total_error,
        "skipped_by_size": skipped_by_size,
    }


def run(logger: Any, config: ConfigParser) -> Dict[str, Any]:
    """文件完整性检查 run 入口

    协调整个文件完整性检查流程，记录开始/结束日志并返回统计。
    """
    task_name = config.get("check", "name", fallback="文件完整性检查")
    app_name = f"{APP_NAME}-{task_name}"

    logger.info("[%s] 开始执行", app_name)
    logger.info("-" * 60)

    result = _run(logger, config)

    logger.info("-" * 60)
    logger.info("[%s] 结束执行", app_name)
    return result
