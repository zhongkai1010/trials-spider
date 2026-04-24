"""标准研究者信息基础数据 run 模块。"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from typing import Dict, Optional

from common.database import DatabaseConfig, SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.tqdm import create_tqdm
from common.worker import worker_run
from database.trials_standard_institutions import fetch_all_trials_standard_institutions
from database.trials_standard_investigators import count_cfdi_groups, fetch_cfdi_group_sample
from utils.config import load_standard_config

from .task import task


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """标准研究者信息基础数据主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    standard_config = load_standard_config(config, logger)
    thread_count = max(1, config.getint(section, "thread_count", fallback=10))
    logger.info("  并发线程数: %d", thread_count)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 查询 trials_standard_institutions 基础数据

    logger.info("步骤2: 查询 trials_standard_institutions 基础数据")
    base_rows = []
    db_step2 = SQLiteClient(standard_config.database_path, standard_config)
    try:
        base_rows = fetch_all_trials_standard_institutions(db_step2)
        logger.info("  基础数据行数: %d", len(base_rows))
    finally:
        db_step2.close()
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 查询待处理总数

    logger.info("步骤3: 从配置获取 cfdi_db_path 并查询待处理总数")
    logger.info("  cfdi_db_path: %s", standard_config.cfdi_db_path)
    read_cfg = DatabaseConfig(
        database_path=standard_config.cfdi_db_path,
        create_if_not_exists=False,
        use_wal_mode=standard_config.use_wal_mode,
        busy_timeout_ms=standard_config.busy_timeout_ms,
        db_max_retries=standard_config.db_max_retries,
        db_retry_delay=standard_config.db_retry_delay,
    )
    read_db = SQLiteClient(standard_config.cfdi_db_path, read_cfg)
    try:
        sample_rows = fetch_cfdi_group_sample(read_db, limit=5)
        total = count_cfdi_groups(read_db)
    finally:
        read_db.close()

    logger.info("  需处理分组数: %d", total)
    logger.info("  查询样例条数: %d", len(sample_rows or []))
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 根据线程数划分任务范围

    logger.info("步骤4: 根据线程数和处理条数划分任务范围")
    ranges = split_tasks(total, thread_count, start_index=0)
    logger.info("  切片数量: %d", len(ranges))
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 多线程处理

    logger.info("步骤5: 开启多线程池按任务范围处理")
    inserted = 0
    updated = 0
    skipped = 0
    error = 0
    processed = 0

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
                        standard_config=standard_config,
                        standard_institution_rows=base_rows,
                        start=start,
                        end=end,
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
    """标准研究者信息基础数据 run 入口。"""
    return worker_run(section, config, run_func=_run, logger=logger)
