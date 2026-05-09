"""CDE 勘误单任务逻辑

根据传入的缺失页码列表，循环调用 fetch_single_page_content 下载到 download_dir，带进度条。
"""

import logging
from pathlib import Path
from typing import Any, Dict, List

import aiofiles

from common.browser_asyn import create_browser, create_context_and_goto
from common.tqdm import create_tqdm
from utils.browser import fetch_single_page_content
from utils.types import ErratumConfig


async def task(
    missing_pages: List[int],
    total_items: int,
    config: ErratumConfig,
    logger: logging.Logger,
    playwright: Any,
) -> Dict[str, int]:
    """根据缺失页码列表下载到 download_dir，带进度条。

    Args:
        missing_pages: 待下载的页码列表（由 run 计算并传入）
        total_items: 总记录数（用于生成文件名）
        config: 勘误配置（含 CDE / 浏览器）
        logger: 日志记录器
        playwright: Playwright 实例（由 run 创建并传入）

    Returns:
        {"processed": 处理数, "success": 成功数, "error": 失败数}
    """
    result: Dict[str, int] = {"processed": 0, "success": 0, "error": 0}
    if not missing_pages:
        return result

    download_dir = Path(config.download_dir)
    total_count = len(missing_pages)
    download_dir.mkdir(parents=True, exist_ok=True)
    page_timeout = config.page_timeout
    max_refresh_retries = config.max_refresh_retries

    pbar = create_tqdm(
        total=total_count,
        desc=config.name or "勘误",
        unit="页",
    )
    browser = None
    context = None
    try:
        browser = await create_browser(playwright, config)
        try:
            context, page, _ = await create_context_and_goto(
                browser,
                config,
                config.target_url,
            )
        except Exception as e:
            logger.error("  创建上下文并打开页面失败: %s", e, exc_info=True)
            if browser:
                await browser.close()
            result["error"] = total_count
            pbar.update(total_count)
            return result

        for page_num in missing_pages:
            try:
                (
                    registration_number,
                    new_total_items,
                    new_number_items,
                    html_content,
                ) = await fetch_single_page_content(
                    page,
                    page_num=page_num,
                    logger=logger,
                    page_timeout=page_timeout,
                    max_retries=max_refresh_retries,
                )

                # 文件名：total_items-当前条号-注册号.html（与 update 一致便于勘误）
                diff_total_items = new_total_items - total_items
                old_number_items = new_number_items - diff_total_items
                filename = f"{total_items}-{old_number_items}-{registration_number}.html"

                result["processed"] += 1
                result["success"] += 1
                out_path = download_dir / filename
                try:
                    async with aiofiles.open(out_path, "w", encoding="utf-8") as f:
                        await f.write(html_content)
                    logger.info("  第 %d 页下载成功: %s", page_num, filename)
                except Exception as e:  # noqa: BLE001
                    logger.error("  写入文件失败: %s，错误: %s", out_path, e)
                    result["error"] += 1
                pbar.set_postfix(页=page_num, 文件=filename)
            except RuntimeError as e:
                result["processed"] += 1
                result["error"] += 1
                logger.error("  第 %d 页下载失败: %s", page_num, str(e))
                pbar.set_postfix(页=page_num, 文件="失败")
            pbar.update(1)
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
        pbar.close()

    return result
