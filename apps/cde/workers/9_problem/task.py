"""NMPA 共性问题公示单任务。

按计划 ``work_plan`` 的下标区间执行若干 ``(tab_name, page_number)``：必要时切换 tab，
填写分页并监听 getCommonQuestionList，写入 cde_problem。
单任务失败时关闭浏览器并从当前下标重试，次数由配置 max_browser_restarts 控制。

职责边界：仅处理本线程任务下标区间；不创建线程池；不调用 split_tasks。
"""

import logging
from contextlib import closing
from typing import Any, Dict, List, Tuple

from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.cde_problem import insert_cde_problem_batch
from playwright.sync_api import sync_playwright
from utils.browser import close_browser, restart_browser
from utils.page_accept import content_id_from_url
from utils.page_problem import (
    PROBLEM_FIRST_TAB,
    click_problem_laypage_confirm,
    fill_problem_page_input,
    switch_problem_tab,
)
from utils.types import ProblemConfig


def _records_from_common_question_response(data: Dict[str, Any]) -> list[Dict[str, Any]]:
    """从 getCommonQuestionList 响应 JSON 中取出 records 列表。"""
    inner = data.get("data")
    if not isinstance(inner, dict):
        inner = {}
    raw = inner.get("records")
    if not isinstance(raw, list):
        return []
    return [r for r in raw if isinstance(r, dict)]


def task(
    work_plan: List[Tuple[str, int]],
    start_idx: int,
    end_idx: int,
    thread_id: int,
    problem_config: ProblemConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理 ``work_plan[start_idx:end_idx)`` 的共性问题列表任务。

    Args:
        work_plan: ``(tab 名称, 页码)`` 顺序列表，页码从 1 起。
        start_idx: 起始下标（含）。
        end_idx: 结束下标（不含）。
        thread_id: 线程序号，用于日志与 tqdm。
        problem_config: worker 配置。
        logger: 日志器。

    Returns:
        ``inserted`` / ``skipped`` / ``error`` 计数。
    """
    # region 步骤1: 参数与运行环境校验

    target_url = (problem_config.target_url or "").strip()
    if not target_url:
        logger.warning("  线程 %d: target_url 未配置", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    timeout_ms = int(getattr(problem_config, "page_timeout", 600000) or 600000)
    max_restarts = max(1, int(getattr(problem_config, "max_browser_restarts", 5) or 5))
    content_id = content_id_from_url(target_url)
    if not content_id:
        logger.warning("  线程 %d: 无法解析 content_id", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    task_count = end_idx - start_idx
    if task_count <= 0:
        return {"inserted": 0, "skipped": 0, "error": 0}

    # endregion

    # region 步骤2: 初始化进度条与统计变量

    pbar = create_tqdm(
        total=task_count,
        desc=f"线程{thread_id} [任务{start_idx}-{end_idx})",
        unit="条",
        position=thread_id - 1,
        leave=True,
    )

    inserted, skipped, err = 0, 0, 0
    current_idx = start_idx
    restart_count = 0
    browser, context, page = None, None, None
    current_tab: str | None = None

    # endregion

    # region 步骤3: Playwright 按计划循环拉取并写库

    try:
        with sync_playwright() as playwright:
            with closing(SQLiteClient(problem_config.database_path, problem_config)) as db:
                while current_idx < end_idx:
                    tab_name, page_number = work_plan[current_idx]
                    try:
                        if browser is None:
                            browser, context, page = restart_browser(
                                playwright,
                                problem_config,
                                target_url,
                                timeout_ms=timeout_ms,
                            )
                            assert page is not None
                            content = page.locator(f"#{content_id}")
                            content.wait_for(state="attached", timeout=10000)
                            current_tab = PROBLEM_FIRST_TAB
                            logger.info(
                                "  线程 %d 浏览器已就绪，下一任务: tab=%s 第 %d 页",
                                thread_id,
                                tab_name,
                                page_number,
                            )

                        assert page is not None
                        content = page.locator(f"#{content_id}")

                        if current_tab != tab_name:
                            switch_problem_tab(
                                content,
                                page,
                                tab_name,
                                timeout_ms=timeout_ms,
                                logger=logger,
                            )
                            current_tab = tab_name

                        fill_problem_page_input(content, page_number, logger=logger)
                        data = click_problem_laypage_confirm(
                            content,
                            page,
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )
                        records = _records_from_common_question_response(data)

                        inc, skp = insert_cde_problem_batch(
                            db,
                            records,
                            problem_type=tab_name,
                            is_sync=0,
                        )
                        inserted += inc
                        skipped += skp

                        pbar.update(1)
                        current_idx += 1

                    except Exception as exc:
                        logger.error(
                            "  线程 %d 任务 tab=%s 页=%d 异常: %s (重启 %d/%d)，保留下标待重试",
                            thread_id,
                            tab_name,
                            page_number,
                            exc,
                            restart_count + 1,
                            max_restarts,
                            exc_info=True,
                        )
                        close_browser(browser, context)
                        browser, context, page = None, None, None
                        current_tab = None
                        restart_count += 1
                        if restart_count > max_restarts:
                            logger.error("  线程 %d 重启次数已达上限 %d，放弃", thread_id, max_restarts)
                            err = 1
                            break
                else:
                    close_browser(browser, context)
    except Exception as exc:
        logger.error("  线程 %d 执行异常: %s", thread_id, exc, exc_info=True)
        err = 1
        close_browser(browser, context)
    finally:
        pbar.close()

    # endregion

    return {"inserted": inserted, "skipped": skipped, "error": err}
