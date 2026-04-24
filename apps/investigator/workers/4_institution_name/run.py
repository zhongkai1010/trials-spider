"""机构名称规范化 run 模块。"""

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
from utils.config import load_institution_name_config
from utils.types import WorkerConfig

from .task import task_institution


def _open_sqlite_client(worker_config: WorkerConfig) -> SQLiteClient:
    """按 worker 配置创建主库连接（各步骤独立使用）。"""
    return SQLiteClient(worker_config.database_path, worker_config)


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """机构名称规范化主流程（4 步）。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    _ = section
    worker_config = load_institution_name_config(config, logger)
    logger.info("  任务名称: %s", worker_config.name)
    logger.info("  并发线程数: %d", worker_config.thread_count)
    logger.info("  主库路径: %s", worker_config.database_path)
    logger.info("-" * 60)

    # endregion

    processed = 0
    updated = 0
    skipped = 0
    error = 0
    # region 步骤2: 统计 trials_investigator_names 处理总条数

    logger.info("步骤2: 统计 trials_investigator_names 总数")
    db_step2 = _open_sqlite_client(worker_config)
    try:
        names_total = count_trials_investigator_names(db_step2)
        logger.info("  需处理记录数: %d", names_total)
    finally:
        db_step2.close()
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 划分任务范围

    logger.info("步骤3: 根据线程数和处理条数划分任务范围")
    ranges = split_tasks(names_total, worker_config.thread_count, start_index=0)
    logger.info("  切片数量: %d", len(ranges))
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 多线程按区间处理 trials_investigator_names

    logger.info("步骤4: 开启多线程池按任务范围处理 trials_investigator_names")
    if ranges:
        log_config = load_log_config(config, section)
        remove_console_handlers(logger)
        pbar_list = []
        for idx, (start, end) in enumerate(ranges):
            pbar_list.append(
                create_tqdm(
                    total=(end - start + 1),
                    desc=(
                        f"[{worker_config.name}] 步骤4 线程{idx + 1}({start}-{end})"
                    ),
                    unit="条",
                    ncols=120,
                    leave=True,
                    position=idx,
                )
            )
        try:
            with ThreadPoolExecutor(max_workers=worker_config.thread_count) as executor:
                futures = {
                    executor.submit(
                        task_institution,
                        worker_config=worker_config,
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
                    except Exception as e:  # noqa: BLE001
                        error += 1
                        logger.error(
                            "  切片[%d-%d] 执行失败: %s", start, end, e, exc_info=True
                        )
        finally:
            for pbar in pbar_list:
                pbar.close()
            log_config.clear_all = False
            restore_handlers_from_config(logger, log_config)
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 汇总结果

    logger.info("步骤5: 汇总结果")
    logger.info("  trials_investigator_names 处理行数: %d", processed)
    logger.info("  trials_investigator_names 更新: %d 条", updated)
    logger.info("  trials_investigator_names 跳过: %d 条", skipped)
    logger.info("  错误次数: %d", error)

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
    """机构名称规范化 run 入口。"""
    return worker_run(section, config, run_func=_run, logger=logger)
