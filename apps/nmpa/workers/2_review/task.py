"""NMPA 审评进度（在审品种）抓取单任务。

每个 task 单独打开浏览器，独立进度条，循环处理页码范围。
异常时重启浏览器并从当前页重试，次数由配置 max_browser_restarts 控制。
"""

import logging
import time
from contextlib import closing
from typing import Dict

from playwright.sync_api import sync_playwright

from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.nmpa_review import insert_nmpa_review
from utils.browser import close_browser, restart_browser
from utils.page import (
    click_laypage_confirm,
    content_id_from_url,
    fill_page_input,
    set_year_dropdown,
)
from utils.page_review import search_and_get_response_data
from utils.types import ReviewConfig


def task(
    start_page: int,
    end_page: int,
    thread_id: int,
    review_config: ReviewConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理指定页码范围 [start_page, end_page) 的在审品种数据。

    流程：初始化浏览器 → 打开连接 → set_year_dropdown + search → 跳转到起始页
    → 循环：fill_page_input → click_laypage_confirm → 解析 records 写入 nmpa_review → 延时5秒
    """
    target_url = (review_config.target_url or "").strip()
    if not target_url:
        logger.warning("  线程 %d: target_url 未配置", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    timeout_ms = getattr(review_config, "page_timeout", 60000)
    year_val = str(getattr(review_config, "year_range", "") or "").strip() or "全部"
    max_restarts = max(1, int(getattr(review_config, "max_browser_restarts", 5) or 5))
    content_id = content_id_from_url(target_url)
    if not content_id:
        logger.warning("  线程 %d: 无法解析 content_id", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    page_count = end_page - start_page
    if page_count <= 0:
        return {"inserted": 0, "skipped": 0, "error": 0}

    pbar = create_tqdm(
        total=page_count,
        desc=f"线程{thread_id} [页{start_page}-{end_page})",
        unit="页",
        position=thread_id - 1,
        leave=True,
    )

    inserted, skipped, err = 0, 0, 0
    current_page = start_page
    restart_count = 0
    browser, context, page = None, None, None

    try:
        with sync_playwright() as playwright:
            with closing(SQLiteClient(review_config.database_path, review_config)) as db:
                while current_page < end_page:
                    try:
                        if browser is None:
                            browser, context, page = restart_browser(
                                playwright,
                                review_config,
                                target_url,
                                timeout_ms=timeout_ms,
                            )
                            content = page.locator(f"#{content_id}")
                            content.wait_for(state="attached", timeout=10000)
                            set_year_dropdown(content, year_val, logger)
                            search_and_get_response_data(
                                content, page, timeout_ms=timeout_ms, logger=logger
                            )
                            if current_page > 1:
                                fill_page_input(
                                    content, str(current_page), logger=logger
                                )
                                click_laypage_confirm(
                                    content, page,
                                    timeout_ms=timeout_ms,
                                    logger=logger,
                                )
                            if logger:
                                logger.info(
                                    "  浏览器已重启并跳转到第 %d 页", current_page
                                )
                        assert page is not None
                        content = page.locator(f"#{content_id}")

                        fill_page_input(content, str(current_page), logger=logger)
                        data = click_laypage_confirm(content, page, timeout_ms=timeout_ms, logger=logger)
                        records = (data.get("data") or {}).get("records") or []
                        for rec in records:
                            inc, skp = insert_nmpa_review(db, rec)
                            inserted += inc
                            skipped += skp
                        time.sleep(5)
                        pbar.update(1)
                        current_page += 1

                    except Exception as e:
                        logger.error(
                            "  线程 %d 第 %d 页异常: %s (重启 %d/%d)",
                            thread_id,
                            current_page,
                            e,
                            restart_count + 1,
                            max_restarts,
                            exc_info=True,
                        )
                        close_browser(browser, context)
                        browser, context, page = None, None, None
                        restart_count += 1
                        if restart_count > max_restarts:
                            logger.error("  线程 %d 重启次数已达上限 %d，放弃", thread_id, max_restarts)
                            err = 1
                            break
                else:
                    close_browser(browser, context)
    except Exception as e:
        logger.error("  线程 %d 执行异常: %s", thread_id, e, exc_info=True)
        err = 1
        close_browser(browser, context)
    finally:
        pbar.close()

    return {"inserted": inserted, "skipped": skipped, "error": err}
