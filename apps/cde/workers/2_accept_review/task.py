"""NMPA 审评进度（在审品种）抓取单任务。

每个 task 单独打开浏览器，独立进度条，循环处理页码范围。
异常时关闭浏览器并从失败页重试（不回到区间起点），次数由配置 max_browser_restarts 控制。
"""

import logging
from contextlib import closing
from typing import Dict

from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.cde_accept_review import insert_cde_accept_review
from playwright.sync_api import sync_playwright
from utils.browser import close_browser, restart_browser
from utils.page_accept_review import (
    click_laypage_confirm,
    content_id_from_url,
    ensure_year_dropdown_option,
    fill_page_input,
    set_laypage_limits_per_page,
    set_year_dropdown,
    switch_to_review,
)
from utils.types import AcceptReviewConfig


def task(
    start_page: int,
    end_page: int,
    thread_id: int,
    accept_review_config: AcceptReviewConfig,
    logger: logging.Logger,
) -> Dict[str, int]:
    """处理指定页码范围 [start_page, end_page) 的在审品种数据。

    流程：初始化浏览器 → 打开连接 → switch_to_review → set_year_dropdown → set_laypage_limits_per_page(50)
    → 循环：fill_page_input → click_laypage_confirm → 解析 records（acceptid、acceptidCODE 等）
    写入 cde_accept_review → 延时5秒
    累计 skipped 大于 10 时关闭浏览器并提前结束本区间后续页.
    单页失败时游标不前进，重启浏览器后仍拉取同一页。
    """
    # 校验 target_url
    target_url = (accept_review_config.target_url or "").strip()
    if not target_url:
        logger.warning("  线程 %d: target_url 未配置", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    # 读取超时、年份、重启上限与 content 容器 id
    timeout_ms = getattr(accept_review_config, "page_timeout", 600000)
    year_val = str(getattr(accept_review_config, "year_range", "") or "").strip() or "全部"
    max_restarts = max(1, int(getattr(accept_review_config, "max_browser_restarts", 5) or 5))
    content_id = content_id_from_url(target_url)
    if not content_id:
        logger.warning("  线程 %d: 无法解析 content_id", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1}

    # 空页码区间则无可处理页
    page_count = end_page - start_page
    if page_count <= 0:
        return {"inserted": 0, "skipped": 0, "error": 0}

    # 创建本线程 tqdm 进度条
    pbar = create_tqdm(
        total=page_count,
        desc=f"线程{thread_id} [页{start_page}-{end_page})",
        unit="页",
        position=thread_id - 1,
        leave=True,
    )

    # 初始化统计、页码游标、重启计数与浏览器句柄
    inserted, skipped, err = 0, 0, 0
    current_page = start_page
    restart_count = 0
    browser, context, page = None, None, None

    try:
        # 启动 Playwright 与 SQLite 写库上下文
        with sync_playwright() as playwright:
            with closing(SQLiteClient(accept_review_config.database_path, accept_review_config)) as db:
                # 按页循环直至 end_page
                while current_page < end_page:
                    # 本轮待拉取页码；失败时不前进，浏览器重启后仍从该页重试（不回退到 start_page）
                    this_page = current_page
                    try:
                        # 无浏览器则重启、定位 content、切在审 tab、设年份、每页 50 条
                        if browser is None:
                            browser, context, page = restart_browser(
                                playwright,
                                accept_review_config,
                                target_url,
                                timeout_ms=timeout_ms,
                            )
                            content = page.locator(f"#{content_id}")
                            content.wait_for(state="attached", timeout=10000)
                            # 切换到在审品种目录浏览选项卡
                            switch_to_review(accept_review_config, content, page, logger)
                            # 先确认年份选项已加载，失败时进入异常分支重启浏览器
                            ensure_year_dropdown_option(content, year_val, logger)
                            # 按配置设置年份下拉
                            set_year_dropdown(content, year_val, logger)
                            set_laypage_limits_per_page(
                                content, page, "50", timeout_ms=timeout_ms, logger=logger
                            )
                            logger.info(
                                "  浏览器已重启, 在审 tab、年份与每页 50 条已设置, 下一循环将拉取第 %d 页",
                                this_page,
                            )
                        # 每轮重新定位 content，避免句柄过期
                        assert page is not None
                        content = page.locator(f"#{content_id}")
                        # 填写页码并点击确定，拉取 getMenuListHc JSON
                        fill_page_input(content, str(this_page), logger=logger)
                        data = click_laypage_confirm(
                            content, page, timeout_ms=timeout_ms, logger=logger
                        )
                        records = (data.get("data") or {}).get("records") or []
                        # 逐条写入 cde_accept_review 并累加 inserted/skipped
                        for rec in records:
                            inc, skp = insert_cde_accept_review(db, rec)
                            inserted += inc
                            skipped += skp
                        pbar.update(1)
                        current_page = this_page + 1
                        if skipped > 10:
                            logger.info(
                                "  线程 %d: 累计跳过数 %d, 已超过 10, 提前结束页区间",
                                thread_id,
                                skipped,
                            )
                            close_browser(browser, context)
                            browser, context, page = None, None, None
                            break
                    except Exception as e:
                        # 单页失败：打日志、关浏览器、累加重启次数，超限则放弃
                        current_page = this_page
                        logger.error(
                            "  线程 %d 第 %d 页异常: %s (重启 %d/%d)，保留页码待重试",
                            thread_id,
                            this_page,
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
                    # while 未 break 时正常结束，关闭浏览器
                    close_browser(browser, context)
    except Exception as e:
        # 线程级未捕获异常
        logger.error("  线程 %d 执行异常: %s", thread_id, e, exc_info=True)
        err = 1
        close_browser(browser, context)
    finally:
        # 关闭进度条
        pbar.close()

    return {"inserted": inserted, "skipped": skipped, "error": err}
