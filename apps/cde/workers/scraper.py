"""CDE 数据抓取 worker 模块

提供统一的 worker_scraper：加载配置 -> 获取总页数 -> 拆分任务 -> asyncio 并发执行 -> 返回统计。
任务执行：单页抓取、页面范围 process_page_range_async、asyncio.gather 并发，每任务独立创建浏览器。
"""

import asyncio
import logging
from pathlib import Path
from typing import Any, Dict, List, Tuple

from configparser import ConfigParser
from playwright.async_api import async_playwright
from tqdm import tqdm

from common.async_browser import create_browser_async
from common.log import remove_console_handlers, restore_handlers_from_config
from common.thread import split_tasks

from utils.browser import (
    create_context_and_goto_async,
    get_total_pages_async,
    jump_to_page_async,
)
from utils.config import load_scraper_config
from utils.file import get_filename_async, save_page_async

from constants import APP_NAME


async def _process_page_range_async(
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
        position=position,
        leave=False,
    )
    try:
        browser = await create_browser_async(
            playwright,
            headless=browser_config.get("headless", True),
            slow_mo=browser_config.get("slow_mo", 500),
        )
        try:
            context, page = await create_context_and_goto_async(
                browser, browser_config, url
            )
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
            for page_num in range(start_page, end_page + 1):
                try:
                    await jump_to_page_async(page, page_num, logger)
                    filename_retry_limit = browser_config.get("filename_retry_limit", 3)
                    filename = await get_filename_async(page, filename_retry_limit)
                    if not filename:
                        page_timeout = browser_config.get("page_timeout", 60000)
                        max_refresh = browser_config.get("max_refresh_retries", 2)
                        for retry in range(1, max_refresh + 1):
                            logger.info(
                                "任务 %s: 第 %d 页未获取到文件名，刷新页面重试（%d/%d）",
                                range_id,
                                page_num,
                                retry + 1,
                                max_refresh + 1,
                            )
                            await page.reload(
                                wait_until="networkidle", timeout=page_timeout
                            )
                            await page.wait_for_load_state("networkidle")
                            await jump_to_page_async(page, page_num, logger)
                            filename = await get_filename_async(
                                page, filename_retry_limit
                            )
                            if filename:
                                break
                    if not filename:
                        ok, msg = False, "未获取到文件名"
                    else:
                        filepath = await save_page_async(page, filename, save_dir)
                        ok, msg = True, filepath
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
                    pbar.set_postfix(
                        页=page_num, 文件=filename if ok else "未获取到文件名"
                    )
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


async def _run_scraper_tasks_async(
    task_ranges: List[Tuple[int, int]],
    url: str,
    browser_config: dict,
    save_dir_path: Path,
    logger: logging.Logger,
    _concurrency: int,
    config: ConfigParser,
) -> Dict[str, int]:
    """asyncio.gather 并发执行任务、汇总结果，每任务独立创建浏览器，tqdm 期间移除控制台日志。"""
    remove_console_handlers(logger)
    total_processed = 0
    total_success = 0
    total_error = 0

    try:
        async with async_playwright() as playwright:
            coros = [
                _process_page_range_async(
                    start_page,
                    end_page,
                    url,
                    browser_config,
                    save_dir_path,
                    logger,
                    playwright,
                    position=i,
                )
                for i, (start_page, end_page) in enumerate(task_ranges)
            ]
            results = await asyncio.gather(*coros, return_exceptions=True)

            for i, res in enumerate(results):
                if isinstance(res, dict):
                    total_processed += res["processed"]
                    total_success += res["success"]
                    total_error += res["error"]
                else:
                    start_page, end_page = task_ranges[i]
                    total_error += end_page - start_page + 1
                    logger.error(
                        "步骤4: 任务 [%d-%d] 执行失败，错误 = %s",
                        start_page,
                        end_page,
                        res,
                        exc_info=True,
                    )
    finally:
        restore_handlers_from_config(logger, config, clear_all=False)

    return {
        "total_processed": total_processed,
        "total_success": total_success,
        "total_error": total_error,
    }


async def _run_async(logger: Any, config: ConfigParser) -> Dict[str, Any]:
    """CDE 数据抓取异步主流程。"""
    cfg = load_scraper_config(config)

    logger.info("步骤1: 配置加载")
    logger.info(
        "  浏览器配置: headless=%s, viewport=%dx%d, timeout=%dms",
        cfg.browser_config.get("headless"),
        cfg.browser_config.get("viewport_width"),
        cfg.browser_config.get("viewport_height"),
        cfg.browser_config.get("page_timeout"),
    )
    logger.info("  目标URL: %s", cfg.url)
    logger.info("  并发数: %d", cfg.thread_count)
    logger.info("  保存目录: %s", cfg.save_dir)

    total_pages = await get_total_pages_async(cfg.url, cfg.browser_config, logger)
    if total_pages <= 0:
        logger.error("步骤2失败: 无法获取总页数，任务终止")
        return {"ok": False, "total": 0, "inserted": 0, "skipped": 0, "error": 0}
    logger.info("步骤2: 获取总页数，总页数 = %d", total_pages)

    task_ranges = split_tasks(total_pages, cfg.thread_count, start_index=1)
    logger.info(
        "步骤3: 任务范围计算，并发数 = %d，总页数 = %d，共 %d 个任务",
        cfg.thread_count,
        total_pages,
        len(task_ranges),
    )

    save_dir_path = Path(cfg.save_dir)
    stats = await _run_scraper_tasks_async(
        task_ranges,
        cfg.url,
        cfg.browser_config,
        save_dir_path,
        logger,
        cfg.thread_count,
        config,
    )

    logger.info(
        "步骤4: asyncio 并发任务执行，总处理 = %d，成功 = %d，失败 = %d",
        stats["total_processed"],
        stats["total_success"],
        stats["total_error"],
    )

    return {
        "ok": True,
        "total": total_pages,
        "inserted": stats["total_success"],
        "skipped": 0,
        "error": stats["total_error"],
    }


def worker_scraper(
    logger: Any,
    config: ConfigParser,
) -> Dict[str, Any]:
    """CDE 数据抓取 worker：加载配置 -> 获取总页数 -> 拆分任务 -> asyncio 并发执行 -> 返回统计。"""
    return asyncio.run(_run_async(logger, config))
