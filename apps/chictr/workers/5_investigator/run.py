"""ChiCTR 研究者信息解析 run 模块。

职责：
1. 加载配置和初始化
2. 查询 ctr_trials_details 的 is_parsed=1 数据总条数并打印
3. 根据 thread_count 和总条数划分任务范围，打印任务范围明细
4. 加载区域基础 JSON 数据
5. 创建线程池执行任务
6. 汇总结果
"""

import logging
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from configparser import ConfigParser
from multiprocessing import cpu_count
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from apps.chictr.database.trials_details import count_parsed_details
from apps.chictr.utils.config import load_investigator_config
from common.address import load_region_json
from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run

from .task import task


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """ChiCTR 研究者信息解析主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        investigator_config = load_investigator_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    log_config = load_log_config(config, section)
    logger.info("  数据库路径: %s", investigator_config.database_path)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 查询 ctr_trials_details 的 is_parsed=1 的数据总条数并打印

    logger.info("步骤2: 查询 ctr_trials_details 中 is_parsed=1 的数据总条数")
    db = SQLiteClient(investigator_config.database_path, investigator_config)
    try:
        total_count = count_parsed_details(db)
    except Exception as e:
        logger.error("  查询总条数失败: %s", e)
        try:
            db.close()
        except Exception:
            pass
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    finally:
        try:
            db.close()
        except Exception:
            pass

    logger.info("  is_parsed=1 总条数: %d", total_count)
    logger.info("-" * 60)

    if total_count == 0:
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    # endregion

    # region 步骤3: 根据 thread_count 和总条数划分任务范围，打印任务范围明细

    logger.info("步骤3: 根据线程数和总条数划分任务范围")
    thread_count = getattr(investigator_config, "thread_count", None)
    if thread_count is None:
        thread_count = cpu_count() or 1
        logger.info("  线程数: 自动 = %d", thread_count)
    else:
        thread_count = max(1, int(thread_count))
        logger.info("  线程数: %d", thread_count)

    task_ranges: List[Tuple[int, int]] = split_tasks(total_count, thread_count, start_index=0)
    logger.info("  任务数: %d", len(task_ranges))
    logger.info("  任务范围明细（行索引闭区间 [start, end]）:")
    for i, (start_idx, end_idx) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: [%d, %d] (条数: %d)", i, start_idx, end_idx, end_idx - start_idx + 1)
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 加载区域基础 JSON 数据

    logger.info("步骤4: 加载区域基础 JSON 数据")

    json_path_str = (investigator_config.address_json_path or "").strip()
    if not json_path_str:
        logger.error("  [investigator] address_json_path 未配置，无法加载区域基础数据")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": total_count}

    json_path = Path(json_path_str)
    if not json_path.is_absolute():
        json_path = Path(__file__).resolve().parent.parent.parent / json_path

    try:
        region_data = load_region_json(json_path)
    except Exception as e:  # noqa: BLE001
        logger.error("  加载区域基础 JSON 失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": total_count}

    logger.info("-" * 60)

    # endregion

    # region 步骤5: 创建线程池执行任务

    logger.info("步骤5: 创建线程池执行任务")
    remove_console_handlers(logger)

    results: List[Dict[str, int]] = []
    futures: List[Future[Dict[str, int]]] = []

    try:
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            for i, (start_idx, end_idx) in enumerate(task_ranges, 1):
                futures.append(
                    executor.submit(
                        task,
                        start_idx,
                        end_idx,
                        i,
                        investigator_config,
                        region_data,
                        logger,
                    )
                )

            pending = set(futures)
            while pending:
                done, pending = wait(pending, timeout=0.1, return_when=FIRST_COMPLETED)
                for f in done:
                    try:
                        res = f.result()
                        if isinstance(res, dict):
                            results.append(res)
                    except Exception as e:
                        logger.error("  线程执行异常: %s", e, exc_info=True)
    finally:
        restore_handlers_from_config(logger, log_config)

    logger.info("-" * 60)

    # endregion

    # region 步骤6: 汇总结果

    logger.info("步骤6: 汇总结果")
    total_processed = sum(int(r.get("total_processed", 0)) for r in results)
    total_inserted = sum(int(r.get("inserted", 0)) for r in results)
    total_skipped = sum(int(r.get("skipped", 0)) for r in results)
    total_error = sum(int(r.get("error", 0)) for r in results)

    logger.info("  总处理详情条数: %d", total_processed)
    logger.info("  写入研究者条数（新增）: %d", total_inserted)
    logger.info("  跳过（已存在）: %d", total_skipped)
    logger.info("  错误数: %d", total_error)
    if total_processed > 0:
        logger.info(
            "  成功率: %.2f%%",
            ((total_inserted + total_skipped) / max(1, total_processed) * 100),
        )
    logger.info("-" * 60)

    # endregion

    return {
        "ok": total_error == 0,
        "total": total_processed,
        "inserted": total_inserted,
        "skipped": total_skipped,
        "error": total_error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """ChiCTR 研究者信息解析 run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
