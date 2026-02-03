"""CDE 数据比较 run 模块

提供 run 入口及执行逻辑：
1. 加载配置（比较目录、数据库）
2. 扫描子目录并统计需要比较的目录对
3. 读取已比较记录配置（save_dir + status_file）
4. 生成待比较目录对
5. 执行数据比较任务
6. 结果汇总
"""

import logging
from configparser import ConfigParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from apps.cde.constants import DATE_SUBDIR_PATTERN, PAIRS_KEY
from common.file import read_status_pairs, write_status_pairs
from common.log import remove_console_handlers, restore_handlers_form_section
from common.worker import worker_run
from utils.config import load_compare_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """数据比较主流程

    执行流程：
    1. 加载配置（[cde] save_dir、status_file；数据库通用）
    2. 扫描子目录并统计需要比较的目录对
    3. 读取已比较记录配置（save_dir + status_file）
    4. 生成待比较目录对
    5. 执行数据比较任务
    6. 结果汇总
    """
    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")

    try:
        compare_config = load_compare_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # endregion

    # region 步骤2: 扫描子目录并统计需要比较的目录对

    logger.info("步骤2: 扫描子目录并统计需要比较的目录对")

    subdirs = [d for d in Path(compare_config.save_dir).iterdir() if d.is_dir() and DATE_SUBDIR_PATTERN.match(d.name)]
    subdirs.sort(key=lambda x: x.name)

    if len(subdirs) < 2:
        logger.info("  日期子目录不足 2 个，跳过比较")
        return {"ok": True, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}

    logger.info("  比较目录下的子目录（共 %d 个）:", len(subdirs))
    for subdir in subdirs:
        logger.info("    - %s", subdir.name)
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 读取已比较记录配置

    logger.info("步骤3: 读取已比较记录配置")

    status_file_str = (compare_config.status_file or "").strip()
    compared_path: Optional[Path] = None
    compared_set: Set[Tuple[str, str]] = set()

    if status_file_str:
        compared_path = Path(compare_config.save_dir) / status_file_str
        logger.info("  已比较记录文件: %s", compared_path)
        compared_set = read_status_pairs(compared_path, PAIRS_KEY, logger, "已比较目录对")
        if compared_set:
            logger.info("  已比较的目录对（共 %d 对）:", len(compared_set))
            for source_time, compare_time in sorted(compared_set):
                logger.info("    - %s vs %s", source_time, compare_time)
        else:
            logger.info("  已比较的目录对: 0 对")
    else:
        logger.info("  已比较记录: 未配置（禁用跳过）")
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 生成待比较目录对

    logger.info("步骤4: 生成待比较目录对")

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

    # endregion

    # region 步骤5: 执行数据比较任务

    logger.info("步骤5: 执行数据比较任务")

    total_written = 0
    total_errors = 0
    remove_console_handlers(logger)

    try:
        for idx, (source_dir, compare_dir_i, source_time, compare_time) in enumerate(pairs_to_compare, 1):
            logger.info("  处理目录对 %d/%d: %s vs %s", idx, len(pairs_to_compare), source_time, compare_time)
            written, err = task(
                source_dir=source_dir,
                compare_dir=compare_dir_i,
                source_time=source_time,
                compare_time=compare_time,
                compare_config=compare_config,
                database_config=compare_config,
                logger=logger,
            )
            total_written += written
            total_errors += err
            logger.info("    完成，写入=%d，失败=%d", written, err)

            if compared_path is not None:
                compared_set.add((source_time, compare_time))
                write_status_pairs(compared_path, PAIRS_KEY, compared_set, logger, "已比较目录对")

        logger.info("  数据比较完成，总写入=%d，总失败=%d", total_written, total_errors)
    finally:
        restore_handlers_form_section(logger, config, section)

    logger.info("-" * 60)

    # endregion

    # region 步骤6: 结果汇总

    logger.info("步骤6: 结果汇总")
    total = total_written + total_errors
    logger.info("  写入: %d，失败: %d，合计: %d", total_written, total_errors, total)

    # endregion

    return {
        "ok": True,
        "total": total,
        "written": total_written,
        "inserted": total_written,
        "skipped": 0,
        "error": total_errors,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    return worker_run(section, config, run_func=_run, logger=logger)
