"""CDE 滚动更新单任务逻辑

每个 asyncio 任务负责一个页面范围：独立启动浏览器，建 Context/Page，按页抓取，使用本任务独立进度条。
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Tuple

from common.browser import fetch_with_refresh_retry
from common.browser_asyn import create_browser, create_context_and_goto
from common.file import flush_file_buffer
from common.tqdm import create_tqdm
from utils.browser import fetch_single_page_once
from utils.types import UpdateConfig


async def task(
    start_page: int,
    end_page: int,
    config: UpdateConfig,
    logger: logging.Logger,
    playwright: Any,
    position: int,
    total_items: int,
) -> Dict[str, int]:
    """处理指定页面范围：独立启动浏览器，建 Context/Page，按页抓取；使用本任务独立进度条。"""
    result: Dict[str, int] = {"processed": 0, "success": 0, "error": 0}
    range_id = f"{start_page}-{end_page}"
    total_pages = end_page - start_page + 1
    browser = None
    context = None

    download_dir = Path(config.download_dir)
    download_dir.mkdir(parents=True, exist_ok=True)

    pbar = create_tqdm(
        total=total_pages,
        desc=f"{config.name}[{start_page}-{end_page}]",
        unit="页",
        position=position,
    )
    try:
        browser = await create_browser(playwright, config)
        try:
            context, page, response = await create_context_and_goto(browser, config, config.target_url)
        except Exception as e:
            logger.error(
                "任务 %s: 创建上下文并打开页面失败，错误 = %s",
                range_id,
                e,
                exc_info=True,
            )
            if browser is not None:
                await browser.close()
            result["error"] = total_pages
            pbar.update(total_pages)
            return result

        page_timeout = config.page_timeout
        max_refresh_retries = config.max_refresh_retries
        file_batch_size = config.file_batch_size

        # 文件内容缓冲区 (filename, html_content)
        file_buffer: List[Tuple[str, str]] = []

        try:
            for page_num in range(start_page, end_page + 1):
                try:
                    ok, filename, msg = await fetch_with_refresh_retry(
                        page,
                        page_num=page_num,
                        page_timeout=page_timeout,
                        max_retries=max_refresh_retries,
                        logger=logger,
                        range_id=range_id,
                        fetch_fn=fetch_single_page_once,
                        total_items=total_items,
                    )

                    if ok:
                        logger.info("任务 %s: 第 %d 页获取页面内容成功: %s", range_id, page_num, filename)
                        # 成功则将内容加入缓冲区，稍后批量写入磁盘
                        file_buffer.append((filename, msg))  # msg 此时为 html_content

                    result["processed"] += 1
                    if ok:
                        result["success"] += 1
                    else:
                        result["error"] += 1
                        logger.error(
                            "任务 %s: 第 %d 页获取页面内容失败: %s",
                            range_id,
                            page_num,
                            msg,
                        )

                    # 当缓冲区达到批量大小时，执行批量写入
                    if len(file_buffer) >= file_batch_size:
                        await flush_file_buffer(file_buffer, download_dir, logger, range_id)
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
                await flush_file_buffer(file_buffer, download_dir, logger, range_id)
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
