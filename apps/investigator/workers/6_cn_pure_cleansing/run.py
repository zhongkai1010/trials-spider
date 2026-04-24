"""纯中文研究者名称清洗 run 模块。"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from typing import Dict, Optional

from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.tqdm import create_tqdm
from common.worker import worker_run
from database.trials_investigator_names import (
    count_trials_investigator_names_by_category,
    fetch_trials_investigator_names_all_by_category,
)
from utils.config import load_cn_pure_cleansing_config
from utils.types import ThreadWorkerConfig

from .task import (
    CN_PURE_CLEAN_NAME_SPLIT_SPECS,
    task_clean_name,
    task_split_clean_name,
    task_strip_clean_name_special_symbols,
)

_CATEGORY_CN_PURE = "cn_pure"


def _open_sqlite_client(worker_config: ThreadWorkerConfig) -> SQLiteClient:
    """按 worker 配置创建主库连接（各步骤独立使用）。"""
    return SQLiteClient(worker_config.database_path, worker_config)


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, int | bool]:
    """纯中文研究者名称清洗主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    _ = section
    worker_config = load_cn_pure_cleansing_config(config, logger)
    logger.info("  任务名称: %s", worker_config.name)
    logger.info("  并发线程数: %d", worker_config.thread_count)
    logger.info("  主库路径: %s", worker_config.database_path)
    logger.info("-" * 60)

    # endregion

    total = 0
    updated = 0
    skipped = 0
    error = 0
    processed = 0

    # region 步骤2: 查询 category = cn_pure 并打印总数

    logger.info(
        "步骤2: 查询 trials_investigator_names（category = %s）",
        _CATEGORY_CN_PURE,
    )
    db_step2 = _open_sqlite_client(worker_config)
    try:
        total = count_trials_investigator_names_by_category(
            db_step2,
            category=_CATEGORY_CN_PURE,
        )
        logger.info("  符合条件记录总数: %d", total)
    finally:
        db_step2.close()
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 读取数据并多线程规范化 clean_name

    logger.info("步骤3: 读取数据并多线程规范化+写库 clean_name")
    rows: list[dict] = []
    db_step3 = _open_sqlite_client(worker_config)
    try:
        rows = fetch_trials_investigator_names_all_by_category(
            db_step3,
            category=_CATEGORY_CN_PURE,
        )
        ranges = split_tasks(len(rows or []), worker_config.thread_count, start_index=0)
        log_config = load_log_config(config, section)
        remove_console_handlers(logger)
        pbar_list = []
        for idx, (start, end) in enumerate(ranges):
            pbar_list.append(
                create_tqdm(
                    total=(end - start + 1),
                    desc=f"[{worker_config.name}] 步骤3线程{idx + 1}({start}-{end})",
                    unit="条",
                    ncols=120,
                    leave=True,
                    position=idx,
                )
            )
        try:
            if ranges:
                with ThreadPoolExecutor(max_workers=worker_config.thread_count) as executor:
                    futures = {
                        executor.submit(
                            task_clean_name,
                            worker_config=worker_config,
                            rows=rows,
                            start=start,
                            end=end,
                            logger=logger,
                            pbar=pbar_list[idx],
                        ): (start, end)
                        for idx, (start, end) in enumerate(ranges)
                    }
                    for future in as_completed(futures):
                        start, end = futures[future]
                        result = future.result()
                        processed += int(result.get("total", 0))
                        updated += int(result.get("updated", 0))
                        skipped += int(result.get("skipped", 0))
                        error += int(result.get("error", 0))
                        logger.info(
                            "  切片[%d-%d] 完成: total=%d, updated=%d, skipped=%d, error=%d",
                            start,
                            end,
                            int(result.get("total", 0)),
                            int(result.get("updated", 0)),
                            int(result.get("skipped", 0)),
                            int(result.get("error", 0)),
                        )
        finally:
            for pbar in pbar_list:
                pbar.close()
            log_config.clear_all = False
            restore_handlers_from_config(logger, log_config)
        logger.info(
            "  步骤3已处理并写库: processed=%d, updated=%d, skipped=%d, error=%d",
            processed,
            updated,
            skipped,
            error,
        )
    finally:
        db_step3.close()
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 按配置依次拆分 clean_name 并重建记录

    logger.info(
        "步骤4: 按配置依次拆分 clean_name 并重建记录（%s）",
        "、".join(s.log_label for s in CN_PURE_CLEAN_NAME_SPLIT_SPECS),
    )
    split_pass_total = len(CN_PURE_CLEAN_NAME_SPLIT_SPECS)
    for pass_idx, spec in enumerate(CN_PURE_CLEAN_NAME_SPLIT_SPECS, start=1):
        logger.info("  子轮次 %d/%d: %s", pass_idx, split_pass_total, spec.log_label)
        rows_split: list[dict] = []
        db_split = _open_sqlite_client(worker_config)
        try:
            rows_split = fetch_trials_investigator_names_all_by_category(
                db_split,
                category=_CATEGORY_CN_PURE,
            )
        finally:
            db_split.close()

        ranges_split = split_tasks(len(rows_split or []), worker_config.thread_count, start_index=0)
        log_config = load_log_config(config, section)
        remove_console_handlers(logger)
        pbar_list_split = []
        for idx, (start, end) in enumerate(ranges_split):
            pbar_list_split.append(
                create_tqdm(
                    total=(end - start + 1),
                    desc=(
                        f"[{worker_config.name}] 步骤4.{pass_idx}{spec.log_label}"
                        f"线程{idx + 1}({start}-{end})"
                    ),
                    unit="条",
                    ncols=120,
                    leave=True,
                    position=idx,
                )
            )
        try:
            if ranges_split:
                with ThreadPoolExecutor(max_workers=worker_config.thread_count) as executor:
                    futures_split = {
                        executor.submit(
                            task_split_clean_name,
                            worker_config=worker_config,
                            rows=rows_split,
                            start=start,
                            end=end,
                            logger=logger,
                            pbar=pbar_list_split[idx],
                            separator=spec.separator,
                            separator_aliases=list(spec.separator_aliases),
                            log_label=spec.log_label,
                        ): (start, end)
                        for idx, (start, end) in enumerate(ranges_split)
                    }
                    for future in as_completed(futures_split):
                        start, end = futures_split[future]
                        result = future.result()
                        processed += int(result.get("total", 0))
                        updated += int(result.get("updated", 0))
                        skipped += int(result.get("skipped", 0))
                        error += int(result.get("error", 0))
                        logger.info(
                            "  步骤4[%s] 切片[%d-%d] 完成: total=%d, updated=%d, skipped=%d, error=%d",
                            spec.log_label,
                            start,
                            end,
                            int(result.get("total", 0)),
                            int(result.get("updated", 0)),
                            int(result.get("skipped", 0)),
                            int(result.get("error", 0)),
                        )
        finally:
            for pbar in pbar_list_split:
                pbar.close()
            log_config.clear_all = False
            restore_handlers_from_config(logger, log_config)
        logger.info("-" * 60)

    # endregion

    # region 步骤5: 清除 clean_name 杂符号并写库

    logger.info("步骤5: 清除 clean_name 杂符号并写库（问号、冒号、引号、带圈数字等）")
    rows_step5: list[dict] = []
    db_step5 = _open_sqlite_client(worker_config)
    try:
        rows_step5 = fetch_trials_investigator_names_all_by_category(
            db_step5,
            category=_CATEGORY_CN_PURE,
        )
    finally:
        db_step5.close()

    ranges_step5 = split_tasks(len(rows_step5 or []), worker_config.thread_count, start_index=0)
    log_config = load_log_config(config, section)
    remove_console_handlers(logger)
    pbar_list_step5 = []
    for idx, (start, end) in enumerate(ranges_step5):
        pbar_list_step5.append(
            create_tqdm(
                total=(end - start + 1),
                desc=f"[{worker_config.name}] 步骤5线程{idx + 1}({start}-{end})",
                unit="条",
                ncols=120,
                leave=True,
                position=idx,
            )
        )
    try:
        if ranges_step5:
            with ThreadPoolExecutor(max_workers=worker_config.thread_count) as executor:
                futures_step5 = {
                    executor.submit(
                        task_strip_clean_name_special_symbols,
                        worker_config=worker_config,
                        rows=rows_step5,
                        start=start,
                        end=end,
                        logger=logger,
                        pbar=pbar_list_step5[idx],
                    ): (start, end)
                    for idx, (start, end) in enumerate(ranges_step5)
                }
                for future in as_completed(futures_step5):
                    start, end = futures_step5[future]
                    result = future.result()
                    processed += int(result.get("total", 0))
                    updated += int(result.get("updated", 0))
                    skipped += int(result.get("skipped", 0))
                    error += int(result.get("error", 0))
                    logger.info(
                        "  步骤5切片[%d-%d] 完成: total=%d, updated=%d, skipped=%d, error=%d",
                        start,
                        end,
                        int(result.get("total", 0)),
                        int(result.get("updated", 0)),
                        int(result.get("skipped", 0)),
                        int(result.get("error", 0)),
                    )
    finally:
        for pbar in pbar_list_step5:
            pbar.close()
        log_config.clear_all = False
        restore_handlers_from_config(logger, log_config)
    logger.info("-" * 60)

    # endregion

    # region 步骤6: 汇总结果

    logger.info("步骤6: 汇总结果")
    logger.info("  步骤2 统计总数: %d", total)
    logger.info("  已处理条数: %d", processed)
    logger.info("  更新条数: %d", updated)
    logger.info("  跳过条数: %d", skipped)
    logger.info("  错误条数: %d", error)

    # endregion

    return {
        "ok": error == 0,
        "total": processed,
        "inserted": 0,
        "updated": updated,
        "skipped": skipped,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """纯中文研究者名称清洗 run 入口。"""
    return worker_run(section, config, run_func=_run, logger=logger)
