"""CDE 10_unregister 单段任务（异步 Playwright 版）：

处理 [start, end] 区间的注册号：按 batch_tab_count 批量打开页签访问详情页，
根据页面 DOM 判断 delete_status（1=存在，2=已删除/不存在），无法判断则跳过不更新状态。
"""

import asyncio
import logging
from contextlib import closing
from typing import Any, List, Optional, Tuple
from urllib.parse import urlencode, urlparse

from playwright.async_api import Browser, BrowserContext, Page, Playwright

from common.browser_asyn import create_browser, create_browser_context
from common.database import SQLiteClient
from common.tqdm import create_tqdm
from database.trials import update_delete_status_batch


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


# 不存在页：body > main > div:nth-child(2) > div > div > div > div > div.errorBlock 的文本
_ERROR_BLOCK_SELECTOR = "body > main > div:nth-child(2) > div > div > div > div > div.errorBlock"
_ERROR_TEXT = "获取信息失败！"

_REG_TABLE_SELECTOR = "#collapseOne > div > table > tbody > tr:nth-child(1) > td:nth-child(2)"


async def _judge_delete_status_from_page(page: Page, registration_number: str) -> Optional[int]:
    """根据页面 DOM 判断该试验是否存在。1=存在，2=已删除/不存在，None=跳过不更新。"""
    reg_no = (registration_number or "").strip()
    if not reg_no:
        return None
    try:
        # 不存在：errorBlock 文本为「获取信息失败！」
        error_loc = page.locator(_ERROR_BLOCK_SELECTOR)
        if await error_loc.count() > 0:
            text = (await error_loc.first.inner_text()).strip()
            if _ERROR_TEXT in text or text == _ERROR_TEXT:
                return 2

        # 存在：表格第一行第二列与登记号一致
        cell_loc = page.locator(_REG_TABLE_SELECTOR)
        if await cell_loc.count() > 0:
            cell_text = (await cell_loc.first.inner_text()).strip()
            if cell_text == reg_no:
                return 1
    except Exception:
        return None
    return None


async def _open_and_judge(
    context: BrowserContext,
    url: str,
    reg_no: str,
    *,
    timeout_ms: int,
) -> Tuple[str, Optional[int]]:
    """打开新页签访问 url 并判断状态；失败返回 (reg_no, None)。"""
    page: Optional[Page] = None
    try:
        page = await context.new_page()
        await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        status = await _judge_delete_status_from_page(page, reg_no)
        return reg_no, status
    except Exception:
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
    batch_tab_count: int,
    worker_name: str,
    target_url: str,
) -> int:
    """处理 [start, end] 区间的注册号：按 batch_tab_count 批量打开页签并判断 delete_status。"""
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

    browser: Optional[Browser] = None
    context: Optional[BrowserContext] = None
    try:
        browser = await create_browser(playwright, unregister_config)
        context = await create_browser_context(browser, unregister_config)
        timeout_ms = int(getattr(unregister_config, "page_timeout", 60) * 1000)

        batch_size = max(1, batch_tab_count)
        i = 0
        with closing(SQLiteClient(unregister_config.database_path, unregister_config)) as db:
            while i < len(slice_reg):
                batch = slice_reg[i : i + batch_size]
                urls = [_build_detail_url(target_url, r) for r in batch]
                if not urls or not urls[0]:
                    logger.warning("  区间 [%d,%d] 批次 %d: target_url 为空，跳过", start, end, i // batch_size)
                    pbar.update(len(batch))
                    i += len(batch)
                    continue

                judged = await asyncio.gather(
                    *[_open_and_judge(context, url, reg_no, timeout_ms=timeout_ms) for reg_no, url in zip(batch, urls)],
                    return_exceptions=False,
                )

                batch_updates: List[Tuple[str, int]] = []
                for reg_no, status in judged:
                    if status is not None:
                        if status == 2:
                            logger.info("  已删除/不存在: %s", reg_no)
                        batch_updates.append((reg_no, status))
                    # 无论是否判断成功，都推进进度
                    pbar.update(1)

                # 根据 batch_tab_count 批量提交本批更新
                if batch_updates:
                    update_delete_status_batch(db, batch_updates)
                    updated_count += len(batch_updates)

                i += len(batch)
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
