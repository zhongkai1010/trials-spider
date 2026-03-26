"""中文机构分类 run 模块。

该 worker 会把 `trials_institution_similarity` 中相似度较高的匹配落到两张表:
1) 更新 `trials_standard_institutions.aliases`: 追加 `source_name` (去重)，主流程在线程结束后统一写回
2) 更新 `trials_institution_names`: 主流程在线程结束后单事务统一同步 `clean_name` 与省市区/地址, 并置 `is_manual=1`

过滤条件:
- `trials_institution_similarity.similarity >= similarity_followup_above`
- 对同一个 `source_name` 去重: 只保留相似度最高的一条 (相同则按 id 最小)
"""

from __future__ import annotations

import logging
import threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from configparser import ConfigParser
from typing import Dict, Optional

from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks
from common.worker import worker_run
from database.trials_institution_similarity import (
    clear_trials_institution_similarity,
    fetch_followup_deduped_similarity_rows_all,
)
from database.trials_standard_institutions import fetch_standards_by_id_map
from utils.config import load_cn_classification_config
from utils.utils import int_from_stats

from .task import task, task_apply_merged_aliases, task_apply_merged_name_operations


def _run(
    section: str,
    config: ConfigParser,
    logger: logging.Logger,
) -> Dict[str, int | bool]:
    """中文机构分类主流程（基础结构）。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        cls_config = load_cn_classification_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": 0}

    log_config = load_log_config(config, section)
    logger.info("  数据库路径: %s", cls_config.database_path)
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 一次性读取去重后的 similarity 数据

    logger.info("步骤2: 一次性读取需要处理的 similarity 数据（按 source_name 去重）")
    db = SQLiteClient(cls_config.database_path, cls_config)
    threshold = float(getattr(cls_config, "similarity_followup_above", 0.0))
    try:
        pending_rows = fetch_followup_deduped_similarity_rows_all(db, similarity_followup_above=threshold)
    except Exception as e:
        logger.error("  查询失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": 0}
    finally:
        try:
            db.close()
        except Exception:
            pass

    pending_total = len(pending_rows)
    logger.info("  待处理去重后的 similarity 记录总数: %d", pending_total)

    if pending_total <= 0:
        return {"ok": True, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": 0}

    logger.info("-" * 60)

    # endregion

    # region 步骤3: 预加载 trials_standard_institutions 全表

    logger.info("步骤3: 预加载 trials_standard_institutions 全表（供子线程只读查找）")
    db_std = SQLiteClient(cls_config.database_path, cls_config)
    try:
        standards_by_id = fetch_standards_by_id_map(db_std)
    except Exception as e:
        logger.error("  预加载标准机构表失败: %s", e, exc_info=True)
        return {"ok": False, "total": 0, "processed": 0, "updated": 0, "skipped": 0, "error": 0}
    finally:
        try:
            db_std.close()
        except Exception:
            pass

    logger.info("  已加载标准机构记录数: %d", len(standards_by_id))
    logger.info("-" * 60)

    # endregion

    # region 步骤4: 划分任务范围

    logger.info("步骤4: 根据线程数和处理条数划分任务范围")
    thread_count = max(1, cls_config.thread_count)
    logger.info("  线程数: %d", thread_count)

    task_ranges = split_tasks(pending_total, thread_count)
    logger.info("  任务数: %d", len(task_ranges))
    logger.info("-" * 60)

    # endregion

    # region 步骤5: 多线程池组装数据（不写库）

    logger.info("步骤5: 开启多线程池按任务范围组装 name_operations / alias_additions")
    worker_name = getattr(cls_config, "name", "") or "中文机构分类"
    remove_console_handlers(logger)

    processed = 0
    updated = 0
    skipped = 0
    error = 0
    pbar_lock = threading.Lock()
    merged_alias_additions: dict[int, set[str]] = defaultdict(set)
    merged_name_operations: list[dict[str, str]] = []

    try:
        with ThreadPoolExecutor(max_workers=thread_count) as executor:
            future_map = {
                executor.submit(
                    task,
                    start_idx,
                    end_idx,
                    i,
                    logger,
                    position=i - 1,
                    worker_name=worker_name,
                    pbar_lock=pbar_lock,
                    standards_by_id=standards_by_id,
                    rows=pending_rows[start_idx : end_idx + 1],
                ): (start_idx, end_idx)
                for i, (start_idx, end_idx) in enumerate(task_ranges, 1)
            }
            for future in as_completed(future_map):
                stats = future.result()
                processed += int_from_stats(stats, "processed")
                skipped += int_from_stats(stats, "skipped")
                error += int_from_stats(stats, "error")
                no = stats.get("name_operations")
                if isinstance(no, list):
                    for item in no:
                        if isinstance(item, dict):
                            merged_name_operations.append(dict(item))
                aa = stats.get("alias_additions")
                if isinstance(aa, dict):
                    for tid, names in aa.items():
                        try:
                            tid_int = int(tid)
                        except (TypeError, ValueError):
                            continue
                        if isinstance(names, set):
                            merged_alias_additions[tid_int].update(names)
                        elif isinstance(names, (list, tuple, frozenset)):
                            merged_alias_additions[tid_int].update(names)
    finally:
        restore_handlers_from_config(logger, log_config)

    logger.info("-" * 60)

    # endregion

    # region 步骤6: 统一更新 trials_institution_names

    logger.info("步骤6: 统一更新 trials_institution_names（单事务 BEGIN，非 IMMEDIATE）")
    u_rows, z_ops, name_err = task_apply_merged_name_operations(
        cls_config, merged_name_operations, logger
    )
    updated += u_rows
    skipped += z_ops
    if name_err:
        error += 1
    logger.info("  names 受影响行数: %d，未命中操作数: %d", u_rows, z_ops)
    logger.info("-" * 60)

    # endregion

    cleared = 0
    # region 步骤7: 统一回写 trials_standard_institutions.aliases

    logger.info("步骤7: 统一回写 trials_standard_institutions.aliases（单事务 BEGIN，非 IMMEDIATE）")
    if name_err:
        logger.warning(
            "  原因：步骤6（统一更新 trials_institution_names）失败，跳过回写 aliases，避免与 names 状态不一致。"
        )
    else:
        if task_apply_merged_aliases(
            cls_config, standards_by_id, merged_alias_additions, logger
        ):
            error += 1
    logger.info("-" * 60)

    # endregion

    # region 步骤8: 清空 trials_institution_similarity

    logger.info("步骤8: 清空 trials_institution_similarity 数据")
    if name_err:
        logger.warning(
            "  原因：步骤6（统一更新 trials_institution_names）失败，跳过清空 similarity，避免丢失未落库的数据。"
        )
    else:
        db_clear = SQLiteClient(cls_config.database_path, cls_config)
        try:
            cleared = clear_trials_institution_similarity(db_clear)
            logger.info("  已清空记录数: %d", cleared)
        except Exception as e:
            logger.error("  清空失败: %s", e, exc_info=True)
            error += 1
        finally:
            try:
                db_clear.close()
            except Exception:
                pass
    logger.info("-" * 60)

    # endregion

    # region 步骤9: 汇总结果

    logger.info("步骤9: 汇总结果")
    logger.info("  总处理条数: %d", pending_total)
    logger.info("  处理: %d", processed)
    logger.info("  更新: %d", updated)
    logger.info("  跳过: %d", skipped)
    logger.info("  错误数: %d", error)
    if pending_total > 0:
        logger.info("  成功率: %.2f%%", ((processed - error) / pending_total * 100))
    logger.info("-" * 60)

    # endregion

    return {
        "ok": error == 0,
        "total": pending_total,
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
    """中文机构分类 run 入口，供 worker_main_run 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
