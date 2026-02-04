"""CDE 4_compare run 模块

当 last_updated_count == 0 时表示下载目录下 HTML 已全部下载完成，
本 worker 解析所有 HTML、与 cde_trials 表比对，有差异由 task 按 db_batch_size 批量写入、
按 file_batch_size 批量打开文件。
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from apps.cde.constants import LAST_UPDATED_COUNT_KEY
from common.file import read_status_value
from common.log import (
    load_log_config,
    remove_console_handlers,
    restore_handlers_form_section,
    restore_handlers_from_config,
)
from common.thread import split_tasks
from common.worker import worker_run
from utils.config import load_compare_config
from utils.file import stem_to_reg_no

from .task import task


def _run(section: str, config, logger: logging.Logger) -> Dict[str, Any]:
    # region 步骤1: 加载配置

    logger.info("步骤1: 加载配置和初始化")
    try:
        compare_config = load_compare_config(config, logger)
    except Exception as e:
        logger.error("  初始化配置失败: %s", e)
        return {"ok": False, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 确认下载完成（last_updated_count == 0）

    logger.info("步骤2: 读取下载目录状态，确认是否下载完成")
    status_file = Path(compare_config.download_dir) / (compare_config.status_file or "status.json")
    last_updated_count = read_status_value(status_file, LAST_UPDATED_COUNT_KEY, logger, "下载目录状态")
    if last_updated_count is None:
        logger.info("  未读取到 last_updated_count，跳过比较")
        return {"ok": True, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}
    if last_updated_count != 0:
        logger.info("  last_updated_count = %s（仅当 = 0 时表示全部下载完成），跳过比较", last_updated_count)
        return {"ok": True, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("  last_updated_count = 0，开始比较")
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 获取下载目录文件总数，按线程划分范围

    logger.info("步骤3: 获取下载目录文件总数，按线程划分处理范围")
    download_dir = Path(compare_config.download_dir)
    if not download_dir.is_dir():
        logger.error("  下载目录不存在或不是目录: %s", download_dir)
        return {"ok": False, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}

    items: List[Tuple[str, str]] = []
    for f in download_dir.glob("*.html"):
        if not f.is_file():
            continue
        items.append((f.stem, stem_to_reg_no(f.stem)))

    total_files = len(items)
    if total_files == 0:
        logger.info("  下载目录下无 HTML 文件，跳过比较")
        return {"ok": True, "total": 0, "written": 0, "inserted": 0, "skipped": 0, "error": 0}

    thread_count = max(1, getattr(compare_config, "thread_count", 1))
    task_ranges = split_tasks(total_files, thread_count, start_index=0)
    logger.info("  下载目录文件总数: %d", total_files)
    logger.info("  线程数: %d", len(task_ranges))
    for idx, (start, end) in enumerate(task_ranges):
        logger.info("    线程 %d: 处理文件范围 [%d, %d]，共 %d 个", idx + 1, start + 1, end, end - start + 1)
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 执行多线程比较任务

    logger.info("步骤4: 执行多线程数据比较任务（task 内按 db_batch_size 批量提交、file_batch_size 批量读文件）")
    compare_date = datetime.now().strftime("%Y-%m-%d")
    total_errors = 0
    total_written = 0
    remove_console_handlers(logger)
    try:
        with ThreadPoolExecutor(max_workers=len(task_ranges)) as executor:
            future_to_range = {
                executor.submit(
                    task,
                    start,
                    end,
                    compare_config,
                    logger,
                    items=items,
                    compare_date=compare_date,
                    thread_index=thread_idx,
                ): (start, end)
                for thread_idx, (start, end) in enumerate(task_ranges)
            }
            for future in as_completed(future_to_range):
                try:
                    _s, err, written = future.result()
                    total_errors += err
                    total_written += written
                except Exception as e:
                    start, end = future_to_range[future]
                    total_errors += end - start + 1
                    logger.error("    范围 [%d,%d] 异常: %s", start, end, e)
    finally:
        # 恢复控制台 / 文件 handler 时，继续使用当前节点里的 log_filename
        restore_handlers_form_section(logger, config, section)
    written = total_written
    err = total_errors
    logger.info("  数据比较完成，写入=%d，失败=%d", written, err)
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 结果汇总

    logger.info("步骤5: 结果汇总")
    total = written + err
    logger.info("  写入: %d，失败: %d，合计: %d", written, err, total)

    # endregion

    return {
        "ok": True,
        "total": total,
        "written": written,
        "inserted": written,
        "skipped": 0,
        "error": err,
    }


def run(
    section: str,
    config,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    return worker_run(section, config, run_func=_run, logger=logger)
