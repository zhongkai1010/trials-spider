"""CDE 10_unregister 单段任务（异步 Playwright 版）：

处理 [start, end] 区间的注册号：逐个打开页签访问详情页，
根据页面标题判断 delete_status（1=存在，2=已删除/不存在），无法判断则跳过不更新状态。
"""

import logging
from contextlib import closing
from typing import Any, List, Optional, Tuple
from urllib.parse import urlencode, urlparse

from playwright.async_api import Browser, BrowserContext, Page, Playwright

from common.browser_asyn import create_browser, create_browser_context
from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.cde_trials import update_delete_status_batch


def _build_detail_url(target_url: str, registration_number: str) -> str:
    """根据 target_url 与 registration_number 拼出详情页 URL（keywords 参数）。"""
    base = (target_url or "").strip().rstrip("/")
    if not base:
        return ""
    parsed = urlparse(base)
    query = urlencode({"keywords": registration_number.strip()})
    if parsed.query:
        return f"{base}&{query}"
    return f"{base}?{query}"


async def _judge_delete_status_from_page(
    page: Page, registration_number: str, logger: logging.Logger
) -> Optional[int]:
    """根据页面标题判断该试验是否存在。

    页面存在时标题包含登记号（如 "CTR20232561详细信息"），
    不存在时标题不含登记号。
    返回：1=存在，2=已删除/不存在，None=无法判断。
    """
    reg_no = (registration_number or "").strip()
    if not reg_no:
        return None
    try:
        title = (await page.title()).strip()
        if reg_no in title:
            return 1
        # 页面加载成功但标题中不含登记号，视为已删除/不存在
        return 2
    except Exception as e:
        logger.error("  判断页面状态异常 [%s]: %s", reg_no, e, exc_info=True)
        return None


async def _open_and_judge(
    context: BrowserContext,
    url: str,
    reg_no: str,
    *,
    timeout_ms: int,
    logger: logging.Logger,
) -> Tuple[str, Optional[int]]:
    """打开新页签访问 url 并判断状态；失败返回 (reg_no, None)。"""
    page: Optional[Page] = None
    try:
        page = await context.new_page()
        await page.goto(url, wait_until="networkidle", timeout=timeout_ms)
        status = await _judge_delete_status_from_page(page, reg_no, logger)
        return reg_no, status
    except Exception as e:
        logger.error("  打开页面异常 [%s] %s: %s", reg_no, url, e, exc_info=True)
        return reg_no, None
    finally:
        if page is not None:
            try:
                await page.close()
            except Exception:
                pass


async def task(
    start: int,
    end: int,
    reg_numbers: List[str],
    unregister_config: Any,
    logger: logging.Logger,
    *,
    playwright: Playwright,
    position: int,
    worker_name: str,
    target_url: str,
) -> int:
    """处理 [start, end] 区间的注册号：逐个打开页签并判断 delete_status。"""
    updated_count = 0
    slice_reg = reg_numbers[start : end + 1]
    if not slice_reg:
        return 0

    pbar = create_tqdm(
        total=len(slice_reg),
        desc=f"{(worker_name or '').strip() or '注销记录检测'}-线程{position + 1}[{start + 1}-{end + 1}]",
        unit="个",
        position=position,
        leave=True,
    )

    _STATUS_LABEL = {1: "存在", 2: "已删除/不存在"}
    browser: Optional[Browser] = None
    context: Optional[BrowserContext] = None
    try:
        browser = await create_browser(playwright, unregister_config)
        context = await create_browser_context(browser, unregister_config)
        timeout_ms = int(getattr(unregister_config, "page_timeout", 60) * 1000)

        with closing(SQLiteClient(unregister_config.database_path, unregister_config)) as db:
            for reg_no in slice_reg:
                url = _build_detail_url(target_url, reg_no)
                if not url:
                    logger.warning("  target_url 为空，跳过: %s", reg_no)
                    pbar.update(1)
                    continue

                reg_no, status = await _open_and_judge(
                    context, url, reg_no, timeout_ms=timeout_ms, logger=logger
                )
                label = _STATUS_LABEL.get(status, "无法判断，跳过") if status is not None else "无法判断，跳过"
                logger.info("  %s | %s | %s", reg_no, url, label)

                if status is not None:
                    update_delete_status_batch(db, [(reg_no, status)])
                    updated_count += 1

                pbar.update(1)
    finally:
        if context is not None:
            try:
                await context.close()
            except Exception:
                pass
        if browser is not None:
            try:
                await browser.close()
            except Exception:
                pass
        pbar.close()

    return updated_count
