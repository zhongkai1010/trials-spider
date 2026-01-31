"""CDE 数据抓取单任务逻辑

每个 asyncio 任务负责一个页面范围：独立启动浏览器，建 Context/Page，按页抓取，使用本任务独立进度条。
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Tuple

from common.browser import BrowserConfig
from common.browser_asyn import create_browser, create_context_and_goto
from common.file import flush_file_buffer
from common.tqdm import create_tqdm
from constants import APP_NAME
from utils.browser import fetch_single_page_once
from utils.types import ScraperConfig


async def task(
    start_page: int,
    end_page: int,
    url: str,
    scraper_config: ScraperConfig,
    browser_config: BrowserConfig,
    total_items: int,
    logger: logging.Logger,
    playwright: Any,
    position: int,
) -> Dict[str, int]:
    """处理指定页面范围：独立启动浏览器，建 Context/Page，按页抓取；使用本任务独立进度条。"""
    """
    Args:
        start_page: 开始页码
        end_page: 结束页码
        url: 目标 URL
        scraper_config: 抓取任务配置
        browser_config: 浏览器配置
        total_pages: 总页数
        logger: 日志记录器
        playwright: Playwright 浏览器实例
        position: 进度条位置
    
    Returns:
        Dict[str, int]: 处理结果
        - processed: 处理页数
        - success: 成功页数
        - error: 失败页数
    """

    result: Dict[str, int] = {"processed": 0, "success": 0, "error": 0}
    range_id = f"{start_page}-{end_page}"
    total_count = end_page - start_page + 1
    browser = None
    context = None
    save_dir = Path(scraper_config.save_dir)

    pbar = create_tqdm(
        total=total_count,
        desc=f"{APP_NAME}[{start_page}-{end_page}]",
        unit="页",
        position=position,
    )
    try:
        browser = await create_browser(playwright, browser_config)
        try:
            context, page = await create_context_and_goto(browser, browser_config, url)
        except Exception as e:
            logger.error(
                "任务 %s: 创建上下文并打开页面失败，错误 = %s",
                range_id,
                e,
                exc_info=True,
            )
            if browser is not None:
                await browser.close()
            result["error"] = total_count
            pbar.update(total_count)
            return result

        page_timeout = browser_config.page_timeout
        max_refresh_retries = scraper_config.max_refresh_retries
        file_batch_size = scraper_config.file_batch_size

        # 文件内容缓冲区 (filename, html_content)
        file_buffer: List[Tuple[str, str]] = []

        try:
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

                        ok, filename, msg = await fetch_single_page_once(
                            page,
                            total_items,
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
                        await flush_file_buffer(file_buffer, save_dir, logger, range_id)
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
                await flush_file_buffer(file_buffer, save_dir, logger, range_id)
                file_buffer.clear()

        finally:
            try:
                if context is not None:
                    await context.close()
            except Exception:
                pass
            try:
                if browser is not None:
                    await browser.close()
            except Exception:
                pass
    finally:
        pbar.close()

    return result
