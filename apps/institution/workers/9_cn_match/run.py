"""中文匹配 run 模块。

职责：
1. 加载配置和初始化
2. 预加载 trials_standard_institutions 全量数据并展开 aliases，构建 raw_clean_name 索引
3. 加载标准地址解析用 region JSON（省/市/区）
4. 获取 cn_match 候选记录总数（category=cn_pure 且 is_manual=0）
5. 根据线程数和处理条数划分任务范围
6. 开启多线程池按任务范围处理（任务内部仅使用预加载索引匹配，不再访问 standard 表）
7. 汇总结果
"""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from pathlib import Path
from typing import Dict, Optional

from apps.institution.utils.utils import build_standard_index_for_cn_match
from common.address import load_region_json
from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run
from database.trials_institution_names import count_candidates
from database.trials_standard_institutions import fetch_all_standard_for_cn_match
from utils.config import load_cn_match_config

from .task import task


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """中文匹配主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        match_config = load_cn_match_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": 0}

    log_config = load_log_config(config, section)
    logger.info("  数据库路径: %s", match_config.database_path)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 预加载 standard 表并展开 aliases

    logger.info("步骤2: 预加载标准机构列表（含 aliases 展开）")
    standard_index: Dict[str, Dict[str, object]] = {}
    db = SQLiteClient(match_config.database_path, match_config)
    try:
        standard_list = fetch_all_standard_for_cn_match(db)
        logger.info("  预加载标准机构可匹配名称数: %d", len(standard_list))
        standard_index = build_standard_index_for_cn_match(standard_list)
        del standard_list
        logger.info("  raw_clean_name 去重索引键数: %d", len(standard_index))

    except Exception as e:
        logger.error("  加载标准机构列表失败: %s", e)
        try:
            db.close()
        except Exception:
            pass
        return {"ok": False, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": 0}

    # endregion

    # region 步骤3: 加载标准地址 JSON（省/市/区）

    logger.info("步骤3: 加载标准地址解析用 region JSON（省/市/区）")
    standard_region_json = None
    if getattr(match_config, "standard_address_json_file", ""):
        addr_json_path = Path(match_config.standard_address_json_file)
        if addr_json_path.exists():
            standard_region_json = load_region_json(addr_json_path)
            logger.info("  标准地址解析文件已加载: %s", addr_json_path)
        else:
            logger.warning(
                "  标准地址解析文件不存在，跳过加载: %s",
                addr_json_path,
            )
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 获取需要处理的记录总数

    logger.info("步骤4: 获取 cn_match 候选记录总数（category=cn_pure 且 is_manual=0）")
    try:
        total_rows = count_candidates(db, category="cn_pure", is_manual=0)
    except Exception as e:
        logger.error("  查询失败: %s", e)
        try:
            db.close()
        except Exception:
            pass
        return {"ok": False, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": 0}
    finally:
        try:
            db.close()
        except Exception:
            pass

    logger.info("  需要处理的记录总数: %d", total_rows)
    logger.info("-" * 60)

    if total_rows <= 0:
        return {"ok": True, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": 0}

    # endregion

    # region 步骤5: 根据线程数和处理条数划分任务范围

    logger.info("步骤5: 根据线程数和处理条数划分任务范围")
    thread_count = max(1, match_config.thread_count)
    logger.info("  线程数: %d", thread_count)

    task_ranges = split_tasks(total_rows, thread_count)
    logger.info("  任务数: %d", len(task_ranges))
    logger.info("  任务范围明细（行索引闭区间 [start, end]）:")
    for i, (start_idx, end_idx) in enumerate(task_ranges, 1):
        logger.info("    任务 %d: [%d, %d] (条数: %d)", i, start_idx, end_idx, end_idx - start_idx + 1)
    logger.info("-" * 60)

    # endregion

    # region 步骤6: 开启多线程池按任务范围处理

    logger.info("步骤6: 开启多线程池按任务范围处理")
    worker_name = getattr(match_config, "name", "") or "中文匹配"
    remove_console_handlers(logger)

    processed = 0
    updated = 0
    skipped = 0
    error = 0
    pbar_lock = threading.Lock()

    try:
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            future_map = {
                executor.submit(
                    task,
                    start_idx,
                    end_idx,
                    i,
                    match_config,
                    logger,
                    position=i - 1,
                    worker_name=worker_name,
                    pbar_lock=pbar_lock,
                    standard_index=standard_index,
                    standard_region_json=standard_region_json,
                ): (start_idx, end_idx)
                for i, (start_idx, end_idx) in enumerate(task_ranges, 1)
            }
            for future in as_completed(future_map):
                stats = future.result()
                processed += stats.get("processed", 0)
                updated += stats.get("updated", 0)
                skipped += stats.get("skipped", 0)
                error += stats.get("error", 0)
    finally:
        restore_handlers_from_config(logger, log_config)

    logger.info("-" * 60)

    # endregion

    # region 步骤7: 汇总结果

    logger.info("步骤7: 汇总结果")
    logger.info("  总处理条数: %d", total_rows)
    logger.info("  处理: %d", processed)
    logger.info("  更新: %d", updated)
    logger.info("  跳过: %d", skipped)
    logger.info("  错误数: %d", error)
    if total_rows > 0:
        logger.info("  成功率: %.2f%%", ((processed - error) / total_rows * 100))
    logger.info("-" * 60)

    # endregion

    return {
        "ok": error == 0,
        "total": total_rows,
        "processed": processed,
        "updated": updated,
        "skipped": skipped,
        "error": error,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, int | bool]:
    """中文匹配 run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
