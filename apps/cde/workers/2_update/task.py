"""CDE 滚动更新单任务逻辑

每个 asyncio 任务负责一个页面范围：独立启动浏览器，建 Context/Page，按页抓取，使用本任务独立进度条。
"""

import logging
from pathlib import Path
from typing import Any, Dict

from tqdm import tqdm

from constants import APP_NAME

from common.async_browser import create_browser_async
from utils.browser import create_context_and_goto_async, jump_to_page_async
from utils.check import is_html_complete
from utils.file import get_filename_async, save_page_async


async def task(
    start_page: int,
    end_page: int,
    url: str,
    browser_config: dict,
    save_dir: Path,
    logger: logging.Logger,
    playwright: Any,
    position: int,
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
                            logger.info(
                                "任务 %s: 第 %d 页跳转或获取文件名失败，刷新页面重试（%d/%d）",
                                range_id,
                                page_num,
                                refresh_attempt,
                                max_refresh_retries,
                            )
                            await page.reload(wait_until="networkidle", timeout=page_timeout)
                            await page.wait_for_load_state("networkidle")

                        jump_ok = await jump_to_page_async(page, page_num, logger)
                        if not jump_ok:
                            if refresh_attempt < max_refresh_retries:
                                continue
                            ok, msg = False, "跳转页面失败"
                            break

                        filename = await get_filename_async(page)
                        if not filename:
                            if refresh_attempt < max_refresh_retries:
                                continue
                            ok, msg = False, "未获取到文件名"
                            break

                        # 校验 HTML 内容完整性
                        try:
                            html_content = await page.content()
                            if not is_html_complete(html_content):
                                if refresh_attempt < max_refresh_retries:
                                    continue
                                ok, msg = False, "内容不完整"
                                break
                        except Exception:
                            if refresh_attempt < max_refresh_retries:
                                continue
                            ok, msg = False, "内容不完整"
                            break

                        filepath = await save_page_async(page, filename, save_dir)
                        ok, msg = True, filepath
                        break

                    result["processed"] += 1
                    if ok:
                        result["success"] += 1
                        logger.info(
                            "任务 %s 范围 [%d-%d]: 第 %d 页已保存到 %s",
                            range_id,
                            start_page,
                            end_page,
                            page_num,
                            msg,
                        )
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

            logger.info(
                "任务 %s: 页面范围 [%d-%d] 处理完成，成功 = %d，失败 = %d",
                range_id,
                start_page,
                end_page,
                result["success"],
                result["error"],
            )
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
