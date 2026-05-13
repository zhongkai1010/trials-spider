"""NMPA 共性问题公示：分页写库辅助。

在 ``run.py`` 中完成打开页、读取 ``layui-tab-title``、各 tab 的 ``click_problem_tab_listen`` 后，
由本模块按页补拉 ``getCommonQuestionList`` 并写入 ``cde_problem``。

分页方式对齐 ``apps/cde/workers/8_breakthrough/task.py``（fill + confirm + 写库）；
接口解析见 ``utils.page_problem``。
"""

import logging
from typing import Any, Dict, Optional

from common.database import SQLiteClient
from database.cde_problem import insert_cde_problem_batch
from playwright.sync_api import Locator, Page
from utils.page_problem import (
    cap_problem_pages,
    click_problem_laypage_confirm,
    fill_problem_page_input,
    pages_from_common_question_response,
    records_from_common_question_response,
)

PROBLEM_TAB_ACCEPTANCE = "受理共性问题"
PROBLEM_TAB_GENERAL = "常见一般性技术问题"
PROBLEM_TAB_CHEMICAL = "化学仿制药共性问题"

PROBLEM_TYPE_ACCEPTANCE = PROBLEM_TAB_ACCEPTANCE
PROBLEM_TYPE_GENERAL = PROBLEM_TAB_GENERAL
PROBLEM_TYPE_CHEMICAL = PROBLEM_TAB_CHEMICAL


def task_process_tab_after_click(
    content: Locator,
    page: Page,
    db: SQLiteClient,
    *,
    tab_click_json: Dict[str, Any],
    problem_type: str,
    max_pages: int,
    timeout_ms: int,
    logger: logging.Logger,
    step_name: str,
    tab_title: str,
    pbar: Optional[Any] = None,
) -> tuple[int, int]:
    """当前 tab 已切换且 ``tab_click_json`` 为点击 tab 时的列表响应：按页补拉并写入 ``cde_problem``。

    Args:
        content: 列表页 ``content_*`` 根定位器。
        page: Playwright 页面对象。
        db: 已打开的数据库客户端。
        tab_click_json: ``click_problem_tab_listen`` 返回的 JSON（含第 1 页数据）。
        problem_type: 写入 ``cde_problem.problem_type`` 的固定值。
        max_pages: ``max_pages`` 配置，``<0`` 表示不截断。
        timeout_ms: 等待接口超时（毫秒）。
        logger: 日志器。
        step_name: 用于 debug 日志的步骤名（如 ``步骤3``）。
        tab_title: tab 标题，用于 debug 日志。
        pbar: 可选 ``tqdm`` 进度条；传入时由本函数按页 ``update(1)``，且不再重复打印总页数日志。

    Returns:
        ``(inserted, skipped)`` 本 tab 累计计数。
    """
    raw_pages = pages_from_common_question_response(tab_click_json)
    pages = cap_problem_pages(raw_pages, max_pages)
    if pbar is None:
        logger.info(
            "  接口总页数 pages=%d，本次处理 %d 页（max_pages=%d）",
            raw_pages,
            pages,
            max_pages,
        )

    if pages <= 0:
        logger.info("  本 tab 无分页数据，跳过写库")
        return 0, 0

    inserted, skipped = 0, 0
    for page_no in range(1, pages + 1):
        if page_no > 1:
            fill_problem_page_input(content, page_no, logger=logger)
            page_json = click_problem_laypage_confirm(
                content,
                page,
                timeout_ms=timeout_ms,
                logger=logger,
            )
        else:
            page_json = tab_click_json

        records = records_from_common_question_response(page_json)
        inc, skp = insert_cde_problem_batch(
            db,
            records,
            problem_type=problem_type,
            is_sync=0,
        )
        inserted += inc
        skipped += skp
        logger.debug(
            "  %s 「%s」第 %d/%d 页: 新增 %d, 跳过 %d",
            step_name,
            tab_title,
            page_no,
            pages,
            inc,
            skp,
        )
        if pbar is not None:
            pbar.update(1)

    return inserted, skipped
