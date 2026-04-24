"""中文研究者名称匹配 run 模块。"""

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
from database.trials_investigator_names import count_trials_investigator_names
from database.trials_standard_investigators import fetch_all_for_institution_name_sync
from utils.config import load_cn_match_config

from .task import task


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, int | bool]:
    """中文研究者名称匹配主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    worker_config = load_cn_match_config(config, logger)
    thread_count = max(1, config.getint(section, "thread_count", fallback=20))
    logger.info("  任务名称: %s", worker_config.name)
    logger.info("  并发线程数: %d", thread_count)
    logger.info("  主库路径: %s", worker_config.database_path)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 读取 trials_standard_investigators 全量标准数据

    logger.info("步骤2: 读取 trials_standard_investigators 全量标准数据")
    db_step2 = SQLiteClient(worker_config.database_path, worker_config)
    standard_rows: list[dict] = []
    try:
        standard_rows = fetch_all_for_institution_name_sync(db_step2)
        logger.info("  标准研究者记录数: %d", len(standard_rows))
    finally:
        db_step2.close()
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 查询 trials_investigator_names 待处理总数

    logger.info("步骤3: 查询 trials_investigator_names 待处理总数")
    db_step3 = SQLiteClient(worker_config.database_path, worker_config)
    try:
        total = count_trials_investigator_names(db_step3)
        logger.info("  需处理记录数: %d", total)
    finally:
        db_step3.close()
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 划分任务范围

    logger.info("步骤4: 根据线程数和处理条数划分任务范围")
    ranges = split_tasks(total, thread_count, start_index=0)
    logger.info("  切片数量: %d", len(ranges))
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 多线程处理

    logger.info("步骤5: 开启多线程池按任务范围处理")
    processed = 0
    inserted = 0
    updated = 0
    skipped = 0
    error = 0
    if ranges:
        log_config = load_log_config(config, section)
        remove_console_handlers(logger)
        pbar_list = []
        for idx, (start, end) in enumerate(ranges):
            pbar_list.append(
                create_tqdm(
                    total=(end - start + 1),
                    desc=f"[{config.get(section, 'name')}] 线程{idx + 1}({start}-{end})",
                    unit="条",
                    ncols=120,
                    leave=True,
                    position=idx,
                )
            )
        try:
            with ThreadPoolExecutor(max_workers=thread_count) as executor:
                futures = {
                    executor.submit(
                        task,
                        worker_config=worker_config,
                        start=start,
                        end=end,
                        standard_rows=standard_rows,
                        logger=logger,
                        pbar=pbar_list[idx],
                    ): (start, end)
                    for idx, (start, end) in enumerate(ranges)
                }
                for future in as_completed(futures):
                    start, end = futures[future]
                    try:
                        result = future.result()
                        processed += int(result.get("total", 0))
                        inserted += int(result.get("inserted", 0))
                        updated += int(result.get("updated", 0))
                        skipped += int(result.get("skipped", 0))
                        error += int(result.get("error", 0))
                        logger.info(
                            "  切片[%d-%d] 完成: total=%d, inserted=%d, updated=%d, skipped=%d, error=%d",
                            start,
                            end,
                            int(result.get("total", 0)),
                            int(result.get("inserted", 0)),
                            int(result.get("updated", 0)),
                            int(result.get("skipped", 0)),
                            int(result.get("error", 0)),
                        )
                    except Exception as e:  # noqa: BLE001
                        error += 1
                        logger.error("  切片[%d-%d] 执行失败: %s", start, end, e, exc_info=True)
        finally:
            for pbar in pbar_list:
                pbar.close()
            log_config.clear_all = False
            restore_handlers_from_config(logger, log_config)
    logger.info("-" * 60)

    # endregion

    # region 步骤6: 汇总结果

    logger.info("步骤6: 汇总结果")
    logger.info("  总处理条数: %d", processed)
    logger.info("  插入条数: %d", inserted)
    logger.info("  更新条数: %d", updated)
    logger.info("  跳过条数: %d", skipped)
    logger.info("  错误条数: %d", error)

    # endregion

    return {
        "ok": error == 0,
        "total": processed,
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """中文研究者名称匹配 run 入口。"""
    return worker_run(section, config, run_func=_run, logger=logger)
