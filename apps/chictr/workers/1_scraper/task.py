"""ChiCTR 列表抓取单页任务: 解析当前页表格并写入/更新 ctr_trials.

提供唯一入口 task(page, page_num, db, timeout_table_ms, logger), 供 run.py 按页调用.
"""

import logging
from typing import Any, Tuple

from apps.chictr.utils.browser import get_table_rows_from_page
from common.database import SQLiteClient
from database.trials import (
    exists_by_registration_number,
    insert_trial,
    update_trial_by_registration_number,
)


def task(
    page: Any,
    page_num: int,
    db: SQLiteClient,
    timeout_table_ms: int,
    logger: logging.Logger,
) -> Tuple[int, int, int, int]:
    """处理单页列表数据: 解析表格, 按登记号写入或更新 ctr_trials.

    Args:
        page: Playwright 当前页 (已处于该页).
        page_num: 当前页码 (用于日志).
        db: 数据库客户端.
        timeout_table_ms: 等待表格可见超时 (毫秒).
        logger: 日志对象.

    Returns:
        (inserted, updated, error_count, exists_count):
        - inserted: 本页新增条数
        - updated: 本页更新条数
        - error_count: 本页失败条数
        - exists_count: 本页中已存在的条数 (与 updated 相同, 供 run 累计判断是否提前停止)
    """
    rows_data = get_table_rows_from_page(page, timeout_table_ms, logger)
    logger.info("  第 %d 页获取到 %d 条表格数据", page_num, len(rows_data))

    inserted = 0
    updated = 0
    error_count = 0
    exists_count = 0

    for row in rows_data:
        rn = (row.get("registration_number") or "").strip()
        if not rn:
            continue
        try:
            if exists_by_registration_number(db, rn):
                update_trial_by_registration_number(
                    db,
                    rn,
                    research_title=row.get("research_title"),
                    institution=row.get("institution"),
                    trial_id=row.get("trial_id"),
                    research_type=row.get("research_type"),
                    registration_time=row.get("registration_time"),
                    history_url=row.get("history_url"),
                )
                updated += 1
                exists_count += 1
            else:
                insert_trial(
                    db,
                    rn,
                    research_title=row.get("research_title"),
                    institution=row.get("institution"),
                    trial_id=row.get("trial_id"),
                    research_type=row.get("research_type"),
                    registration_time=row.get("registration_time"),
                    history_url=row.get("history_url"),
                )
                inserted += 1
        except Exception as e:
            logger.warning("  登记号 %s 处理失败: %s", rn, e)
            error_count += 1

    return (inserted, updated, error_count, exists_count)
