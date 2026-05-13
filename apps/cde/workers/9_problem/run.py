"""NMPA 共性问题公示 run 模块。

步骤1: 加载配置和初始化
步骤2: 打开链接，读取 ul.layui-tab-title 标签内容
步骤3: 点击「受理共性问题」，点击前监听 getCommonQuestionList，分页写入 cde_problem
步骤4: 点击「常见一般性技术问题」，监听接口，分页写入 cde_problem
步骤5: 点击「化学仿制药共性问题」，监听接口，分页写入 cde_problem
步骤6: 汇总结果

数据库由 main 中 run_with_database 初始化。
"""

import logging
from contextlib import closing
from configparser import ConfigParser
from typing import Any, Dict, Optional

from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.tqdm import create_tqdm
from common.worker import worker_run
from playwright.sync_api import sync_playwright
from utils.browser import close_browser, restart_browser
from utils.config import load_problem_config
from utils.page_accept import content_id_from_url
from utils.page_problem import (
    cap_problem_pages,
    click_problem_tab_listen,
    pages_from_common_question_response,
    read_layui_tab_title_labels,
)

from .task import (
    PROBLEM_TAB_ACCEPTANCE,
    PROBLEM_TAB_CHEMICAL,
    PROBLEM_TAB_GENERAL,
    PROBLEM_TYPE_ACCEPTANCE,
    PROBLEM_TYPE_CHEMICAL,
    PROBLEM_TYPE_GENERAL,
    task_process_tab_after_click,
)


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """共性问题抓取主流程。"""

    # region 步骤1: 加载配置和初始化

    logger.info("步骤1: 加载配置和初始化")
    try:
        worker_config = load_problem_config(config, logger)
    except Exception as exc:
        logger.error("  加载配置失败: %s", exc)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 1}

    target_url = (worker_config.target_url or "").strip()
    if not target_url:
        logger.warning("  target_url 未配置，跳过抓取")
        return {"ok": True, "total": 0, "inserted": 0, "skipped": 0, "error": 0}

    content_id = content_id_from_url(target_url)
    if not content_id:
        logger.warning("  无法解析 content_id")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 1}

    timeout_ms = int(getattr(worker_config, "page_timeout", 600000) or 600000)
    max_pages = int(getattr(worker_config, "max_pages", -1) or -1)
    max_attempts = max(1, int(getattr(worker_config, "max_browser_restarts", 5) or 5))

    log_config = load_log_config(config, section)
    logger.info("-" * 60)

    # endregion

    inserted, skipped, err = 0, 0, 0

    remove_console_handlers(logger)
    try:
        for attempt in range(1, max_attempts + 1):
            browser, context, page = None, None, None
            run_inserted, run_skipped = 0, 0
            try:
                with sync_playwright() as playwright:
                    with closing(SQLiteClient(worker_config.database_path, worker_config)) as db:
                        browser, context, page = restart_browser(
                            playwright,
                            worker_config,
                            target_url,
                            timeout_ms=timeout_ms,
                        )
                        assert page is not None
                        page_for_tabs = page
                        content = page_for_tabs.locator(f"#{content_id}")
                        content.wait_for(state="attached", timeout=10000)

                        def run_tab_step(
                            step_label: str,
                            tab_title: str,
                            problem_type: str,
                            tab_json: Dict[str, Any],
                        ) -> tuple[int, int]:
                            """根据首次监听 JSON 的分页总数创建进度条，再分页写库。"""
                            raw_pages = pages_from_common_question_response(tab_json)
                            pages = cap_problem_pages(raw_pages, max_pages)
                            logger.info(
                                "  接口总页数 pages=%d，本次处理 %d 页（max_pages=%d）",
                                raw_pages,
                                pages,
                                max_pages,
                            )
                            pbar = None
                            if pages > 0:
                                pbar = create_tqdm(
                                    total=pages,
                                    desc=f"{step_label}「{tab_title}」",
                                    unit="页",
                                    position=0,
                                    leave=True,
                                )
                            try:
                                return task_process_tab_after_click(
                                    content,
                                    page_for_tabs,
                                    db,
                                    tab_click_json=tab_json,
                                    problem_type=problem_type,
                                    max_pages=max_pages,
                                    timeout_ms=timeout_ms,
                                    logger=logger,
                                    step_name=step_label,
                                    tab_title=tab_title,
                                    pbar=pbar,
                                )
                            finally:
                                if pbar is not None:
                                    pbar.close()

                        # region 步骤2: 读取 layui-tab-title

                        logger.info("步骤2: 打开链接，获取 ul.layui-tab-title 标签内容")
                        tab_labels = read_layui_tab_title_labels(content)
                        logger.info(
                            "  layui-tab-title 共 %d 项: %s",
                            len(tab_labels),
                            " | ".join(tab_labels),
                        )
                        logger.info("-" * 60)

                        # endregion

                        # region 步骤3: 受理共性问题

                        logger.info(
                            "步骤3: 点击「%s」，点击前监听 getCommonQuestionList，分页写入 cde_problem",
                            PROBLEM_TAB_ACCEPTANCE,
                        )
                        tab_json = click_problem_tab_listen(
                            content,
                            page_for_tabs,
                            PROBLEM_TAB_ACCEPTANCE,
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )
                        inc, skp = run_tab_step(
                            "步骤3",
                            PROBLEM_TAB_ACCEPTANCE,
                            PROBLEM_TYPE_ACCEPTANCE,
                            tab_json,
                        )
                        run_inserted += inc
                        run_skipped += skp
                        logger.info("-" * 60)

                        # endregion

                        # region 步骤4: 常见一般性技术问题

                        logger.info(
                            "步骤4: 点击「%s」，点击前监听 getCommonQuestionList，分页写入 cde_problem",
                            PROBLEM_TAB_GENERAL,
                        )
                        tab_json = click_problem_tab_listen(
                            content,
                            page_for_tabs,
                            PROBLEM_TAB_GENERAL,
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )
                        inc, skp = run_tab_step(
                            "步骤4",
                            PROBLEM_TAB_GENERAL,
                            PROBLEM_TYPE_GENERAL,
                            tab_json,
                        )
                        run_inserted += inc
                        run_skipped += skp
                        logger.info("-" * 60)

                        # endregion

                        # region 步骤5: 化学仿制药共性问题

                        logger.info(
                            "步骤5: 点击「%s」，点击前监听 getCommonQuestionList，分页写入 cde_problem",
                            PROBLEM_TAB_CHEMICAL,
                        )
                        tab_json = click_problem_tab_listen(
                            content,
                            page_for_tabs,
                            PROBLEM_TAB_CHEMICAL,
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )
                        inc, skp = run_tab_step(
                            "步骤5",
                            PROBLEM_TAB_CHEMICAL,
                            PROBLEM_TYPE_CHEMICAL,
                            tab_json,
                        )
                        run_inserted += inc
                        run_skipped += skp
                        logger.info("-" * 60)

                        # endregion

                inserted, skipped = run_inserted, run_skipped
                err = 0
                break
            except Exception as exc:
                logger.error(
                    "  共性问题流程异常 (第 %d/%d 次): %s",
                    attempt,
                    max_attempts,
                    exc,
                    exc_info=True,
                )
                if attempt >= max_attempts:
                    err = 1
                else:
                    logger.warning("  将重试整段浏览器流程")
            finally:
                close_browser(browser, context)
    finally:
        restore_handlers_from_config(logger, log_config)

    # region 步骤6: 汇总结果

    logger.info("步骤6: 汇总结果")
    total = inserted + skipped + err
    logger.info(
        "  总处理数: %d, 新增: %d, 跳过: %d, 失败标记: %d",
        total,
        inserted,
        skipped,
        err,
    )
    logger.info("-" * 60)

    # endregion

    return {
        "ok": err == 0,
        "total": total,
        "inserted": inserted,
        "skipped": skipped,
        "error": err,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """共性问题 run 入口，供 worker_main_run / worker_main 调用。"""
    return worker_run(section, config, run_func=_run, logger=logger)
