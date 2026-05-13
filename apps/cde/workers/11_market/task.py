"""NMPA 上市药品（上市后变更公示）单任务。

每个 task 先处理本分片的 ``is_downloaded=0`` 详情（单浏览器顺序打开详情页），再单独打开浏览器，
按页码区间循环请求 getPostMarketList 并写入 cde_market_drug。分页与 ``tests/cde/11_market/test_open_market_list.py`` 一致。
单页失败时关闭浏览器并从失败页重试，次数由配置 max_browser_restarts 控制。

职责边界：仅处理本线程页码区间；不调用 ``split_tasks``；详情与列表分属两次 Playwright 会话。
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from typing import Any, Dict

from common.browser_sync import create_browser, create_browser_context, create_browser_page
from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.cde_market_drug import (
    upsert_cde_market_drug_batch,
    list_cde_market_drug_pending_detail,
    update_cde_market_drug_from_detail,
)
from playwright.sync_api import sync_playwright
from utils.browser import close_browser, restart_browser
from utils.page_accept import content_id_from_url
from utils.page_market import (
    click_market_laypage_confirm,
    fill_market_page_input,
    postmarket_detail_url,
    scrape_postmarket_detail_fields,
    set_market_laypage_limits_per_page,
)
from utils.types import MarketConfig


def _records_from_post_market_response(data: Dict[str, Any]) -> list[Dict[str, Any]]:
    """从 getPostMarketList 响应 JSON 中取出 records 列表。"""
    inner = data.get("data")
    if not isinstance(inner, dict):
        inner = {}
    raw = inner.get("records")
    if not isinstance(raw, list):
        return []
    return [r for r in raw if isinstance(r, dict)]


def _run_market_drug_detail_batch(
    codes: list[str],
    thread_id: int,
    market_config: MarketConfig,
    logger: logging.Logger,
) -> dict[str, int]:
    """单线程内顺序打开详情页、解析并更新 ``cde_market_drug``，置 ``is_downloaded=1``。"""
    if not codes:
        return {"detail_ok": 0, "detail_error": 0}
    timeout_ms = int(getattr(market_config, "page_timeout", 600000) or 600000)
    detail_ok, detail_err = 0, 0
    pbar = create_tqdm(
        total=len(codes),
        desc=f"线程{thread_id}详情",
        unit="条",
        position=thread_id - 1,
        leave=True,
    )
    try:
        with sync_playwright() as playwright:
            browser = create_browser(playwright, market_config)
            context = create_browser_context(browser, market_config)
            page = create_browser_page(context)
            page.set_default_timeout(timeout_ms)
            try:
                with closing(SQLiteClient(market_config.database_path, market_config)) as db:
                    for code in codes:
                        url = postmarket_detail_url(code)
                        try:
                            page.goto(url, timeout=timeout_ms)
                            payload = scrape_postmarket_detail_fields(
                                page, timeout_ms=timeout_ms, logger=logger
                            )
                            update_cde_market_drug_from_detail(db, code, payload)
                            detail_ok += 1
                        except Exception as exc:  # noqa: BLE001
                            logger.warning(
                                "  线程 %d acceptid_code=%s 详情失败: %s",
                                thread_id,
                                code,
                                exc,
                            )
                            detail_err += 1
                        pbar.update(1)
            finally:
                context.close()
                browser.close()
    finally:
        pbar.close()
    return {"detail_ok": detail_ok, "detail_error": detail_err}


def run_market_drug_details_only_parallel(
    market_config: MarketConfig,
    logger: logging.Logger,
    *,
    thread_count: int,
) -> dict[str, int]:
    """无列表抓取时，按 ``thread_count`` 线程并行拉取全部待下载详情并汇总计数。"""
    tc = max(1, thread_count)
    with closing(SQLiteClient(market_config.database_path, market_config)) as db:
        pending = list_cde_market_drug_pending_detail(db)
    if not pending:
        logger.info("  无待下载详情的记录（is_downloaded=0）")
        return {"detail_ok": 0, "detail_error": 0}

    logger.info("  待下载详情总条数: %d，并行线程: %d", len(pending), tc)
    shards: list[list[str]] = [[] for _ in range(tc)]
    for i, code in enumerate(pending):
        shards[i % tc].append(code)

    detail_ok, detail_err = 0, 0
    with ThreadPoolExecutor(max_workers=tc) as executor:
        futures = [
            executor.submit(_run_market_drug_detail_batch, shard, tid, market_config, logger)
            for tid, shard in enumerate(shards, start=1)
            if shard
        ]
        for fut in as_completed(futures):
            try:
                r = fut.result()
                if isinstance(r, dict):
                    detail_ok += int(r.get("detail_ok", 0))
                    detail_err += int(r.get("detail_error", 0))
            except Exception as exc:  # noqa: BLE001
                logger.error("  详情子任务异常: %s", exc, exc_info=True)
                detail_err += 1

    logger.info("  详情下载完成: 成功 %d, 失败 %d", detail_ok, detail_err)
    return {"detail_ok": detail_ok, "detail_error": detail_err}


def task(
    start_page: int,
    end_page: int,
    thread_id: int,
    market_config: MarketConfig,
    logger: logging.Logger,
    thread_count: int,
) -> Dict[str, int]:
    """处理页码区间 ``[start_page, end_page)`` 的上市后变更列表数据。

    Args:
        start_page: 起始页码（含）。
        end_page: 结束页码（不含）。
        thread_id: 线程序号，用于日志与 tqdm。
        market_config: worker 配置（含 database_path、page_timeout 等）。
        logger: 日志器。
        thread_count: 总线程数，用于待下载详情 ``acceptid_code`` 列表分片。

    Returns:
        ``inserted`` / ``skipped`` / ``error`` / ``detail_ok`` / ``detail_error`` 计数。
    """
    # region 步骤0: 本分片详情（is_downloaded=0）

    detail_ok, detail_err = 0, 0
    with closing(SQLiteClient(market_config.database_path, market_config)) as db:
        pending_all = list_cde_market_drug_pending_detail(db)
    tc = max(1, thread_count)
    codes = [pending_all[i] for i in range(len(pending_all)) if i % tc == thread_id - 1]
    if codes:
        logger.info("  线程 %d: 待发详情（本分片）%d 条", thread_id, len(codes))
        r = _run_market_drug_detail_batch(codes, thread_id, market_config, logger)
        detail_ok = int(r.get("detail_ok", 0))
        detail_err = int(r.get("detail_error", 0))

    # endregion

    # region 步骤1: 参数与运行环境校验

    target_url = (market_config.target_url or "").strip()
    if not target_url:
        logger.warning("  线程 %d: target_url 未配置", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1, "detail_ok": detail_ok, "detail_error": detail_err}

    timeout_ms = int(getattr(market_config, "page_timeout", 600000) or 600000)
    max_restarts = max(1, int(getattr(market_config, "max_browser_restarts", 5) or 5))
    content_id = content_id_from_url(target_url)
    if not content_id:
        logger.warning("  线程 %d: 无法解析 content_id", thread_id)
        return {"inserted": 0, "skipped": 0, "error": 1, "detail_ok": detail_ok, "detail_error": detail_err}

    page_count = end_page - start_page
    if page_count <= 0:
        return {"inserted": 0, "skipped": 0, "error": 0, "detail_ok": detail_ok, "detail_error": detail_err}

    # endregion

    # region 步骤2: 初始化进度条与统计变量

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

    # endregion

    # region 步骤3: Playwright 循环按页拉取并写库

    try:
        with sync_playwright() as playwright:
            with closing(SQLiteClient(market_config.database_path, market_config)) as db:
                while current_page < end_page:
                    this_page = current_page
                    try:
                        if browser is None:
                            browser, context, page = restart_browser(
                                playwright,
                                market_config,
                                target_url,
                                timeout_ms=timeout_ms,
                            )
                            assert page is not None
                            content = page.locator(f"#{content_id}")
                            content.wait_for(state="attached", timeout=10000)
                            set_market_laypage_limits_per_page(
                                content,
                                page,
                                "50",
                                timeout_ms=timeout_ms,
                                logger=logger,
                            )
                            logger.info(
                                "  线程 %d 浏览器已就绪（每页 50 条），下一循环将拉取第 %d 页",
                                thread_id,
                                this_page,
                            )

                        assert page is not None
                        content = page.locator(f"#{content_id}")

                        fill_market_page_input(content, str(this_page), logger=logger)
                        data = click_market_laypage_confirm(
                            content,
                            page,
                            timeout_ms=timeout_ms,
                            logger=logger,
                        )
                        records = _records_from_post_market_response(data)

                        inc, skp = upsert_cde_market_drug_batch(db, records, is_sync=0)
                        inserted += inc
                        skipped += skp

                        pbar.update(1)
                        current_page = this_page + 1

                    except Exception as exc:
                        current_page = this_page
                        logger.error(
                            "  线程 %d 第 %d 页异常: %s (重启 %d/%d)，保留页码待重试",
                            thread_id,
                            this_page,
                            exc,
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
    except Exception as exc:
        logger.error("  线程 %d 执行异常: %s", thread_id, exc, exc_info=True)
        err = 1
        close_browser(browser, context)
    finally:
        pbar.close()

    # endregion

    return {
        "inserted": inserted,
        "skipped": skipped,
        "error": err,
        "detail_ok": detail_ok,
        "detail_error": detail_err,
    }
