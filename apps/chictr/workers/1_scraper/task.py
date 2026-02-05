"""ChiCTR 列表抓取单页任务: 解析当前页表格并写入/更新 ctr_trials.

提供唯一入口 task(page, page_num, db, timeout_table_ms, logger), 供 run.py 按页调用.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

from common.database import SQLiteClient
from database.trials import (
    exists_by_registration_number,
    insert_trial,
    update_trial_by_registration_number,
)

CHICTR_BASE_URL = "https://www.chictr.org.cn"


def _get_table_rows_from_page(
    page: Any,
    timeout_table_ms: int,
    logger: logging.Logger,
) -> List[Dict[str, Optional[str]]]:
    """从当前页表格解析数据. 列顺序: 历史版本, 注册号, 注册题目, 研究类型, 注册时间."""
    timeout_ms = timeout_table_ms or 10000
    rows_data: List[Dict[str, Optional[str]]] = []
    try:
        page.wait_for_selector("table tbody tr", timeout=timeout_ms)
        trs = page.query_selector_all("table tbody tr")
        for tr in trs:
            cells = tr.query_selector_all("td")
            if len(cells) < 5:
                continue
            registration_number = (cells[1].inner_text() or "").strip()
            if not registration_number:
                continue

            # 注册题目、研究类型、注册时间
            research_title = (cells[2].inner_text() or "").strip() or None
            research_type = (cells[3].inner_text() or "").strip() or None
            registration_time = (cells[4].inner_text() or "").strip() or None

            # 历史版本链接: 构造完整 URL, 并从中提取 trial_id
            history_anchor = cells[0].query_selector("a")
            history_url = None
            trial_id: Optional[str] = None
            if history_anchor:
                href = history_anchor.get_attribute("href")
                if href and href.strip():
                    raw_href = href.strip()
                    if raw_href.startswith("http://") or raw_href.startswith("https://"):
                        history_url = raw_href
                    elif raw_href.startswith("/"):
                        history_url = f"{CHICTR_BASE_URL}{raw_href}"
                    else:
                        history_url = f"{CHICTR_BASE_URL}/{raw_href}"

                    # 尝试从链接参数中提取 trial_id, 例如 ...proj=XXXX& 或 ...project=XXXX&
                    for key in ("proj=", "project="):
                        if key in raw_href:
                            try:
                                trial_id = raw_href.split(key, 1)[1].split("&", 1)[0]
                            except (IndexError, ValueError):
                                trial_id = None
                            break

            rows_data.append({
                "registration_number": registration_number,
                "research_title": research_title,
                "trial_id": trial_id,
                "research_type": research_type,
                "registration_time": registration_time,
                "history_url": history_url,
            })
    except Exception as e:
        logger.warning("  当前页表格解析异常: %s", e)
    return rows_data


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
    rows_data = _get_table_rows_from_page(page, timeout_table_ms, logger)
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
