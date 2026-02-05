"""ChiCTR 列表抓取 run 模块.

职责:
1. 加载配置和初始化
2. 调用浏览器工具函数, 打开链接并获取总页数 (单独 sync_playwright, 完成后关闭)
3. 按页循环处理表格数据, 根据登记号写入或更新 ctr_trials (单独 sync_playwright)
4. 结果汇总和统计

页面结构 (https://www.chictr.org.cn/searchproj.html):
- 分页信息: 页底 "共 N 页" 文本, 用正则提取 N 作为总页数
- 表格列顺序: 历史版本, 注册号, 注册题目, 研究类型, 注册时间 (tbody tr 的 td 索引 0~4)
"""

import logging
from configparser import ConfigParser
from contextlib import closing
from typing import Any, Dict, Optional

from playwright.sync_api import sync_playwright

from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.database import SQLiteClient
from common.log import load_log_config, remove_console_handlers, restore_handlers_from_config
from common.tqdm import create_tqdm
from common.worker import worker_run
from utils.browser import LIST_BASE_URL, fetch_chictr_total_pages
from utils.config import load_scraper_config

from .task import task

BASE_URL = "https://www.chictr.org.cn/searchproj.html"


def _run(section: str, config: ConfigParser, logger: logging.Logger) -> Dict[str, Any]:
    """ChiCTR 列表抓取主流程. 数据库由 main 中 run_with_database 初始化."""

    # region 步骤1: 加载配置, 初始化参数

    logger.info("步骤1: 加载配置, 初始化参数")
    try:
        scraper_config = load_scraper_config(config, logger)
    except Exception as e:
        logger.error("  加载配置失败: %s", e)
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("-" * 60)

    # endregion

    # region 步骤2: 打开链接并获取总页数 (单独 sync_playwright, 完成后关闭)

    logger.info("步骤2: 打开链接并获取总页数")
    page_timeout = getattr(scraper_config, "page_timeout", 30000) or 30000
    sleep_after_load = config.getfloat("browser", "sleep_page_load_delay", fallback=1.0) or 1.0
    total_pages = fetch_chictr_total_pages(scraper_config, config, logger)
    logger.info("  列表页: %s, 总页数: %d", f"{LIST_BASE_URL}?page=1", total_pages)
    logger.info("-" * 60)

    # endregion

    # region 步骤3: 按页循环处理表格数据 (单独 sync_playwright)

    logger.info("步骤3: 根据总页数循环处理表格数据")
    inserted = 0
    updated = 0
    error_count = 0
    cumulative_exists = 0
    exists_cumulative_count = scraper_config.exists_cumulative_count
    timeout_table_ms = config.getint("browser", "timeout_table_visible", fallback=10000) or 10000

    log_config = load_log_config(config, section, log_filename=scraper_config.log_filename)
    pbar = create_tqdm(total=total_pages, desc="ChiCTR 列表抓取", unit="页")
    try:
        remove_console_handlers(logger)
        with closing(SQLiteClient(scraper_config.database_path, scraper_config)) as db:
            with sync_playwright() as playwright:
                browser = create_browser(playwright, scraper_config)
                try:
                    context = create_browser_context(browser, scraper_config)
                    page = create_browser_page(context)
                    try:
                        for page_num in range(1, total_pages + 1):
                            if exists_cumulative_count >= 0:
                                cumulative_exists = exists_cumulative_count
                            page.goto(BASE_URL + "?page=" + str(page_num), timeout=page_timeout)
                            if sleep_after_load:
                                page.wait_for_timeout(int(sleep_after_load * 1000))

                            page_inserted, page_updated, page_error, page_exists = task(
                                page, page_num, db, timeout_table_ms, logger
                            )
                            inserted += page_inserted
                            updated += page_updated
                            error_count += page_error
                            cumulative_exists += page_exists
                            pbar.update(1)
                            if exists_cumulative_count >= 0 and page_exists >= exists_cumulative_count:
                                logger.info(
                                    "  本页已存在数 %d >= exists_cumulative_count %d, 停止抓取",
                                    page_exists,
                                    exists_cumulative_count,
                                )
                                break

                            if page_num < total_pages:
                                next_page = page_num + 1
                                page.goto(BASE_URL + "?page=" + str(next_page), timeout=page_timeout)
                                if sleep_after_load:
                                    page.wait_for_timeout(int(sleep_after_load * 1000))
                                logger.info("  处理完第 %d 页表格, 已跳转至第 %d 页", page_num, next_page)
                        # 翻页循环结束
                    finally:
                        context.close()
                finally:
                    browser.close()
    finally:
        pbar.close()
        restore_handlers_from_config(logger, log_config)

    logger.info("-" * 60)

    # endregion

    # region 步骤4: 汇总处理结果

    logger.info("步骤4: 汇总处理结果")
    total = inserted + updated + error_count
    logger.info("  新增: %d, 更新: %d, 失败: %d, 合计: %d", inserted, updated, error_count, total)

    # endregion

    return {
        "ok": True,
        "total": total,
        "inserted": inserted,
        "skipped": updated,
        "error": error_count,
    }


def run(
    section: str,
    config: ConfigParser,
    logger: Optional[logging.Logger] = None,
) -> Dict[str, Any]:
    """ChiCTR 列表抓取 run 入口, 供 worker_main_run 调用."""
    return worker_run(section, config, run_func=_run, logger=logger)
