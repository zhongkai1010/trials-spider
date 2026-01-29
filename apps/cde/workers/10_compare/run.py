"""CDE 数据比较 run 模块

提供 run 入口及执行逻辑：
1. 加载配置（比较目录、数据库）
2. 扫描子目录并统计需要比较的目录对
3. 读取已比较记录配置（compared_file）
4. 数据库初始化
5. 循环需要比较的目录对，调用 task.py 进行比较
6. 结果汇总
"""

import logging
import re
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from common.log import remove_console_handlers, restore_handlers_from_config
from constants import APP_NAME
from database.db import initialize_database_and_table

from utils.compare import save_compared_pair
from utils.config import load_compare_config

from .task import task

_DATE_SUBDIR_PATTERN = re.compile(r"^\d{8}$")


def _load_compared_set(path: Path) -> Set[Tuple[str, str]]:
    """从 JSON 文件加载已比较的 (source_time, compare_time) 集合。"""
    if not path.exists():
        return set()
    try:
        import json

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {tuple(p) for p in data.get("pairs", [])}
    except (OSError, json.JSONDecodeError):
        return set()


def _run(logger: logging.Logger, config: ConfigParser) -> Dict[str, Any]:
    """数据比较主流程

    执行流程：
    1. 加载配置（[compare].compare_dir；数据库通用）
    2. 扫描子目录并统计需要比较的目录对
    3. 读取已比较记录配置（[compare].compared_file）
    4. 数据库初始化
    5. 循环需要比较的目录对，调用 task.py 进行比较
    6. 结果汇总
    """
    logger.info("步骤1: 加载配置和初始化")

    cfg = load_compare_config(config)
    database_path = cfg.get("database_path")
    use_wal_mode = cfg.get("use_wal_mode", True)
    compare_dir_str = cfg.get("compare_dir", "").strip()
    thread_count = cfg.get("thread_count", 10)

    if not compare_dir_str:
        logger.error("  [compare] 比较目录 compare_dir 未配置")
        return {"ok": False, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 解析 compare_dir 路径（支持相对路径和绝对路径）
    config_path = Path(__file__).resolve().parent.parent.parent / "config.ini"
    compare_dir = Path(compare_dir_str)
    if not compare_dir.is_absolute():
        compare_dir = (config_path.parent / compare_dir_str).resolve()
    else:
        compare_dir = compare_dir.resolve()

    if not database_path or not str(database_path).strip():
        logger.error("  数据库路径不能为空")
        return {"ok": False, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("  比较目录: %s", compare_dir)
    logger.info("  数据库: %s，WAL=%s", database_path, use_wal_mode)
    logger.info("  并发线程数: %d", thread_count)
    logger.info("-" * 60)

    logger.info("步骤2: 扫描子目录并统计需要比较的目录对")

    if not compare_dir.is_dir():
        logger.error("  比较目录不存在或不是目录: %s", compare_dir)
        return {"ok": False, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}

    # 扫描所有日期子目录
    subdirs = [d for d in compare_dir.iterdir() if d.is_dir() and _DATE_SUBDIR_PATTERN.match(d.name)]
    subdirs.sort(key=lambda x: x.name)

    if len(subdirs) < 2:
        logger.info("  日期子目录不足 2 个，跳过比较")
        return {"ok": True, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("  比较目录下的子目录（共 %d 个）:", len(subdirs))
    for subdir in subdirs:
        logger.info("    - %s", subdir.name)
    logger.info("-" * 60)

    logger.info("步骤3: 读取已比较记录配置")
    compared_file = cfg.get("compared_file", "history.json").strip()
    if compared_file:
        compared_path = compare_dir / compared_file
        logger.info("  已比较记录文件: %s", compared_path)
        compared_set = _load_compared_set(compared_path)
        if compared_set:
            logger.info("  已比较的目录对（共 %d 对）:", len(compared_set))
            for source_time, compare_time in sorted(compared_set):
                logger.info("    - %s vs %s", source_time, compare_time)
        else:
            logger.info("  已比较的目录对: 0 对")
    else:
        compared_path = None
        compared_set = set()
        logger.info("  已比较记录: 未配置（禁用跳过）")
    logger.info("-" * 60)

    # 生成需要比较的目录对
    pairs_to_compare: List[Tuple[Path, Path, str, str]] = []
    for i in range(1, len(subdirs)):
        source_dir = subdirs[i - 1]
        compare_dir_i = subdirs[i]
        source_time = source_dir.name
        compare_time = compare_dir_i.name

        if (source_time, compare_time) not in compared_set:
            pairs_to_compare.append((source_dir, compare_dir_i, source_time, compare_time))

    logger.info("  需要比较的目录对: %d 对", len(pairs_to_compare))
    for source_dir, compare_dir_i, source_time, compare_time in pairs_to_compare:
        logger.info("    - %s vs %s", source_time, compare_time)
    logger.info("-" * 60)

    logger.info("步骤4: 数据库初始化")
    try:
        database_path_str = initialize_database_and_table(
            logger=logger,
            database_path=database_path,
            create_if_not_exists=cfg.get("create_if_not_exists", True),
            use_wal_mode=use_wal_mode,
            busy_timeout_ms=cfg.get("busy_timeout_ms", 30000),
        )
        logger.info("  数据库初始化成功，路径=%s", database_path_str)
    except RuntimeError as exc:
        logger.error("  数据库初始化失败: %s", str(exc))
        return {"ok": False, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    logger.info("步骤5: 执行数据比较任务")
    total_written = 0
    total_errors = 0

    # 移除控制台处理器，避免日志干扰进度条显示
    remove_console_handlers(logger)

    try:
        for idx, (source_dir, compare_dir_i, source_time, compare_time) in enumerate(pairs_to_compare, 1):
            logger.info("  处理目录对 %d/%d: %s vs %s", idx, len(pairs_to_compare), source_time, compare_time)
            written, err = task(
                source_dir=source_dir,
                compare_dir=compare_dir_i,
                source_time=source_time,
                compare_time=compare_time,
                database_path=str(database_path_str),
                use_wal_mode=use_wal_mode,
                thread_count=thread_count,
                logger=logger,
                busy_timeout_ms=cfg.get("busy_timeout_ms", 30000),
            )
            total_written += written
            total_errors += err
            logger.info("    完成，写入=%d，失败=%d", written, err)

            # 更新已比较记录
            if compared_path is not None:
                compared_set.add((source_time, compare_time))
                save_compared_pair(compared_path, compared_set)

        logger.info("  数据比较完成，总写入=%d，总失败=%d", total_written, total_errors)
    finally:
        # 恢复控制台 / 文件 handler 时，继续使用 compare 节点里的 log_filename
        worker_log_filename = config.get("compare", "log_filename", fallback=None)
        if worker_log_filename is not None:
            worker_log_filename = worker_log_filename.strip() or None
        restore_handlers_from_config(
            logger,
            config,
            clear_all=False,
            log_filename_override=worker_log_filename,
        )

    logger.info("-" * 60)

    logger.info("步骤6: 结果汇总")
    total = total_written + total_errors
    logger.info("  写入: %d，失败: %d，合计: %d", total_written, total_errors, total)

    return {"ok": True, "total": total, "written": total_written, "inserted": total_written, "skipped": 0, "error": total_errors}


def run(logger: Any, config: ConfigParser) -> Dict[str, Any]:
    """数据比较 run 入口

    协调整个数据比较流程，记录开始/结束日志并返回统计。
    """
    task_name = config.get("compare", "name", fallback="数据对比")
    app_name = f"{APP_NAME}-{task_name}"

    logger.info("[%s] 开始执行", app_name)
    logger.info("-" * 60)

    result = _run(logger, config)

    logger.info("-" * 60)
    logger.info("[%s] 结束执行", app_name)
    return result
