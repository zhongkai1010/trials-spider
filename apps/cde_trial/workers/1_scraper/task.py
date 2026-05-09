"""CDE 数据抓取单任务逻辑

每个 asyncio 任务负责一个页面范围：独立启动浏览器，建 Context/Page，按页抓取，
解析后按 db_batch_size 批量提交到数据库，使用本任务独立进度条。
"""

import logging
from typing import Any, Dict, List

from apps.cde_trial.utils.page import parse_from_html
from common.browser_asyn import create_browser, create_context_and_goto
from common.database import SQLiteClient
from common.tqdm import create_tqdm
from constants import APP_NAME
from database.cde_trials import upsert_cde_trials_batch
from utils.browser import fetch_single_page_content
from utils.types import ScraperConfig


async def task(
    start_page: int,
    end_page: int,
    config: ScraperConfig,
    logger: logging.Logger,
    playwright: Any,
    position: int,
) -> Dict[str, int]:
    """处理指定页面范围：独立启动浏览器，建 Context/Page，按页抓取；使用本任务独立进度条。

    Args:
        start_page: 开始页码
        end_page: 结束页码
        config: 抓取配置（含 CDE / 数据库 / 浏览器 / scraper）
        logger: 日志记录器
        playwright: Playwright 浏览器实例
        position: 进度条位置

    Returns:
        Dict[str, int]: 处理结果 processed / success / error
    """
    result: Dict[str, int] = {"processed": 0, "success": 0, "error": 0}
    range_id = f"{start_page}-{end_page}"
    total_count = end_page - start_page + 1
    browser = None
    context = None

    db = SQLiteClient(config.database_path, config)

    pbar = create_tqdm(
        total=total_count,
        desc=f"{APP_NAME}[{start_page}-{end_page}]",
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
            result["error"] = total_count
            pbar.update(total_count)
            return result

        page_timeout = config.page_timeout
        max_refresh_retries = config.max_refresh_retries
        db_batch_size = config.db_batch_size

        # 解析数据缓冲区，满 db_batch_size 后批量提交到数据库
        data_buffer: List[Dict] = []

        try:
            for page_num in range(start_page, end_page + 1):
                try:
                    (
                        registration_number,
                        _new_total_items,
                        _new_number_items,
                        html_content,
                    ) = await fetch_single_page_content(
                        page,
                        page_num=page_num,
                        logger=logger,
                        page_timeout=page_timeout,
                        max_retries=max_refresh_retries,
                    )

                    parsed_data = parse_from_html(html_content)
                    parsed_data["is_parsed"] = 1
                    data_buffer.append(parsed_data)

                    result["processed"] += 1
                    result["success"] += 1

                    # 当缓冲区达到批量大小时，批量提交到数据库
                    if len(data_buffer) >= db_batch_size:
                        upsert_cde_trials_batch(db, data_buffer)
                        data_buffer.clear()

                    pbar.set_postfix(页=page_num, 文件=registration_number)
                except RuntimeError as e:
                    result["processed"] += 1
                    result["error"] += 1
                    logger.error(
                        "  任务 %s 范围 [%d-%d]: 第 %d 页失败，%s",
                        range_id,
                        start_page,
                        end_page,
                        page_num,
                        str(e),
                    )
                    pbar.set_postfix(页=page_num, 文件=str(e) or "失败")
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

            # 循环结束后，提交缓冲区中的剩余数据
            if data_buffer:
                upsert_cde_trials_batch(db, data_buffer)
                data_buffer.clear()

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
        try:
            db.close()
        except Exception:
            pass
        pbar.close()

    return result
