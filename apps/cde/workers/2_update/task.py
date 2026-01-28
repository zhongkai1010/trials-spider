"""CDE 滚动更新单任务逻辑

每个 asyncio 任务负责一个页面范围：独立启动浏览器，建 Context/Page，按页抓取，使用本任务独立进度条。
"""

import asyncio
import logging
from pathlib import Path
from typing import Any, Dict, List, Tuple

import aiofiles
from tqdm import tqdm

from constants import APP_NAME

from common.async_browser import create_browser_async
from utils.browser import create_context_and_goto_async, jump_to_page_async
from utils.check import is_html_complete
from utils.file import get_filename_async


async def _fetch_single_page_once(
    page: Any,
    page_num: int,
    logger: logging.Logger,
    range_id: str,
) -> tuple[bool, str, str]:
    """单次尝试抓取一页（不包含刷新重试逻辑）。

    Returns:
        (ok, filename, html_or_message)
        - ok=True: filename 为文件名，html_or_message 为页面 HTML 内容
        - ok=False: filename 可能为空，html_or_message 为错误信息
    """
    # 1. 跳转到指定页
    jump_ok = await jump_to_page_async(page, page_num, logger)
    if not jump_ok:
        return False, "", "跳转页面失败"

    # 2. 获取文件名
    filename = await get_filename_async(page)
    if not filename:
        return False, "", "未获取到文件名"

    # 3. 获取并校验 HTML 内容
    try:
        html_content = await page.content()
    except Exception as e:  # noqa: BLE001
        logger.debug(
            "任务 %s: 第 %d 页获取页面内容异常: %s",
            range_id,
            page_num,
            e,
        )
        return False, filename, "获取页面内容异常"

    if not is_html_complete(html_content):
        return False, filename, "内容不完整"

    return True, filename, html_content


async def _flush_file_buffer(
    buffer: List[Tuple[str, str]],
    save_dir: Path,
    logger: logging.Logger,
    range_id: str,
) -> None:
    """使用 aiofiles 将缓冲中的文件批量写入磁盘。

    Args:
        buffer: 列表，元素为 (filename, html_content)
    """
    if not buffer:
        return

    save_dir.mkdir(parents=True, exist_ok=True)

    async def _write_one(name: str, content: str) -> None:
        filepath = save_dir / f"{name}.html"
        try:
            async with aiofiles.open(filepath, "w", encoding="utf-8") as f:
                await f.write(content)
        except Exception as e:  # noqa: BLE001
            logger.error(
                "任务 %s: 写入文件失败: %s，错误: %s",
                range_id,
                filepath,
                e,
            )

    await asyncio.gather(*[_write_one(name, html) for name, html in buffer])


async def task(
    start_page: int,
    end_page: int,
    url: str,
    browser_config: dict,
    save_dir: Path,
    logger: logging.Logger,
    playwright: Any,
    position: int,
    file_batch_size: int = 100,
) -> Dict[str, int]:
    """处理指定页面范围：独立启动浏览器，建 Context/Page，按页抓取；使用本任务独立进度条。"""
    result: Dict[str, int] = {"processed": 0, "success": 0, "error": 0}
    range_id = f"{start_page}-{end_page}"
    total_pages = end_page - start_page + 1
    context = None

    pbar = tqdm(
        total=total_pages,
        desc=f"{APP_NAME}[{start_page}-{end_page}]",
        unit="页",
        ncols=120,
        position=position,
        leave=True,
    )
    try:
        browser = await create_browser_async(
            playwright,
            headless=browser_config.get("headless", True),
            slow_mo=browser_config.get("slow_mo", 500),
        )
        try:
            context, page = await create_context_and_goto_async(browser, browser_config, url)
        except Exception as e:
            logger.error(
                "任务 %s: 创建上下文并打开页面失败，错误 = %s",
                range_id,
                e,
                exc_info=True,
            )
            await browser.close()
            result["error"] = total_pages
            pbar.update(total_pages)
            return result

        # 文件内容缓冲区 (filename, html_content)
        file_buffer: List[Tuple[str, str]] = []

        try:
            page_timeout = browser_config.get("page_timeout", 60000)
            max_refresh_retries = browser_config.get("max_refresh_retries", 2)

            for page_num in range(start_page, end_page + 1):
                try:
                    ok = False
                    msg = ""
                    filename = ""

                    for refresh_attempt in range(max_refresh_retries + 1):
                        if refresh_attempt > 0:
                            logger.debug(
                                "任务 %s: 第 %d 页跳转或获取文件名失败，刷新页面重试（%d/%d）",
                                range_id,
                                page_num,
                                refresh_attempt,
                                max_refresh_retries,
                            )
                            try:
                                await page.reload(wait_until="networkidle", timeout=page_timeout)
                            except Exception as e:  # noqa: BLE001
                                logger.debug(
                                    "任务 %s: 第 %d 页刷新页面异常: %s",
                                    range_id,
                                    page_num,
                                    e,
                                )
                                if refresh_attempt < max_refresh_retries:
                                    continue
                                ok, msg = False, "刷新页面失败"
                                break

                        ok, filename, msg = await _fetch_single_page_once(
                            page=page,
                            page_num=page_num,
                            logger=logger,
                            range_id=range_id,
                        )

                        if ok:
                            # 成功则将内容加入缓冲区，稍后批量写入磁盘
                            file_buffer.append((filename, msg))  # msg 此时为 html_content
                            break

                        # 失败但还有重试机会，则继续循环；否则退出
                        if refresh_attempt < max_refresh_retries:
                            continue
                        break

                    result["processed"] += 1
                    if ok:
                        result["success"] += 1
                    else:
                        result["error"] += 1
                        logger.error(
                            "任务 %s 范围 [%d-%d]: 第 %d 页失败，%s",
                            range_id,
                            start_page,
                            end_page,
                            page_num,
                            msg,
                        )

                    # 当缓冲区达到批量大小时，执行批量写入
                    if len(file_buffer) >= file_batch_size:
                        await _flush_file_buffer(file_buffer, save_dir, logger, range_id)
                        file_buffer.clear()

                    pbar.set_postfix(页=page_num, 文件=filename if ok else msg or "失败")
                except Exception as e:
                    result["processed"] += 1
                    result["error"] += 1
                    logger.error(
                        "任务 %s 范围 [%d-%d]: 处理第 %d 页异常，错误 = %s",
                        range_id,
                        start_page,
                        end_page,
                        page_num,
                        e,
                        exc_info=True,
                    )
                    pbar.set_postfix(页=page_num, 文件="异常")
                pbar.update(1)

            # 循环结束后，写出缓冲区中的剩余文件
            if file_buffer:
                await _flush_file_buffer(file_buffer, save_dir, logger, range_id)
                file_buffer.clear()

        finally:
            try:
                if context is not None:
                    await context.close()
            except Exception:
                pass
            await browser.close()
    finally:
        pbar.close()

    return result
