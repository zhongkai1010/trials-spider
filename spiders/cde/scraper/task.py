"""CDE 数据抓取任务处理模块

提供线程级别的页面处理逻辑，包括页面抓取、文件保存等功能。
"""

import os
import sys
import time
import threading
from typing import Dict, Optional, Any

from playwright.sync_api import sync_playwright  # type: ignore

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.browser import (
    create_browser,
    create_browser_context,
    create_browser_page,
    cleanup_browser_resources,
    is_browser_connection_error,
)

from spiders.cde.scraper.core.log import (
    format_thread_complete,
    format_thread_start,
    format_browser_connection_error_exit,
    format_cleanup_browser_resources_error,
)
from spiders.cde.scraper.core.utils import (
    go_to_next_trial,
    navigate_to_detail_page,
    incr_stats,
    update_pbar_postfix,
)
from spiders.cde.scraper.page import process_single_page

logger = logging.getLogger(__name__)


def process_pages_range(
    start_page: int,
    end_page: int,
    thread_id: int,
    config: Dict,
    pages_pbar: Optional[Any] = None,
    stats: Optional[Dict] = None,
    pbar_lock: Optional[Any] = None,
    shutdown_event: Optional[threading.Event] = None,
) -> dict:
    """处理指定范围的页面

    Args:
        start_page: 起始页面号
        end_page: 结束页面号
        thread_id: 线程ID
        config: 配置信息字典
        pages_pbar: 页面进度条对象（可选），用于更新页面处理进度

    Returns:
        dict: 处理结果
    """
    # 步骤1: 记录线程启动日志
    logger.info(format_thread_start(thread_id, start_page, end_page))

    # 步骤2: 初始化 Playwright 实例
    with sync_playwright() as playwright:
        # 步骤3: 初始化浏览器资源 (browser, context)
        scraper_config = config.get("scraper", {})
        headless = scraper_config.get("headless", True)
        slow_mo = scraper_config.get("slow_mo", 500)

        browser = create_browser(playwright, headless=headless, slow_mo=slow_mo)
        context = create_browser_context(
            browser,
            viewport_width=scraper_config.get("viewport_width", 1920),
            viewport_height=scraper_config.get("viewport_height", 1080),
            user_agent=scraper_config.get("user_agent"),
            locale=scraper_config.get("locale", "zh-CN"),
            timezone_id=scraper_config.get("timezone", "Asia/Shanghai"),
            permissions=scraper_config.get("permissions", ["geolocation"]),
        )

        # 步骤4: 初始化页面、结果和统计变量
        page = None
        result = {}
        processed_count = 0
        success_count = 0
        fail_count = 0
        total_pages = end_page - start_page + 1

        # 步骤5: 主逻辑 try...finally 块，确保资源最终被清理
        try:
            # 步骤6: 页面初始化与导航
            target_url = scraper_config.get("target_url", "")
            save_dir = scraper_config.get("save_dir")
            page_timeout = scraper_config.get("page_timeout", 30) * 1000

            page = create_browser_page(context)
            detail_page = navigate_to_detail_page(page, target_url)
            go_to_next_trial(detail_page, start_page, shutdown_event=shutdown_event)

            # 步骤7: 循环处理指定范围内的每一页
            for i in range(start_page, end_page + 1):
                # 步骤7.1: 检查外部中断信号
                if shutdown_event and shutdown_event.is_set():
                    logger.warning(f"线程 {thread_id} 检测到关闭信号，正在退出...")
                    break

                # 步骤7.2: 验证页面对象是否有效
                if detail_page is None:
                    logger.error(
                        f"线程 {thread_id} 页面对象为 None，无法处理第 {i} 页，跳过"
                    )
                    processed_count += 1
                    fail_count += 1
                    if pages_pbar:
                        pages_pbar.update(1)
                    if stats:
                        incr_stats(stats, "fail", 1)
                    update_pbar_postfix(pages_pbar, stats, pbar_lock, tip="页面无效")
                    continue

                # 步骤7.3: 处理单个页面（包含内部的异常处理）
                try:
                    page_result = process_single_page(
                        detail_page,
                        i,
                        save_dir,
                        thread_id,
                        start_page,
                        end_page,
                        page_timeout,
                        filename_retry_limit=scraper_config.get(
                            "filename_retry_limit", 3
                        ),
                        shutdown_event=shutdown_event,
                    )
                    processed_count += 1
                    if bool(page_result):
                        success_count += 1
                        if stats:
                            incr_stats(stats, "success", 1)
                        update_pbar_postfix(pages_pbar, stats, pbar_lock)
                    else:
                        fail_count += 1
                        if stats:
                            incr_stats(stats, "fail", 1)
                        update_pbar_postfix(
                            pages_pbar, stats, pbar_lock, tip="保存失败"
                        )

                    if pages_pbar:
                        pages_pbar.update(1)

                    # 步骤7.4: 导航到下一页
                    if i < end_page:
                        go_to_next_trial(
                            detail_page, i + 1, shutdown_event=shutdown_event
                        )

                except KeyboardInterrupt:
                    logger.warning(
                        f"线程 {thread_id} 收到用户中断信号，当前页({i})处理完成后退出"
                    )
                    break
                except Exception as e:
                    processed_count += 1
                    fail_count += 1
                    logger.error(f"线程 {thread_id} 处理第 {i} 页时出错: {e}")
                    if pages_pbar:
                        pages_pbar.update(1)
                    if stats:
                        incr_stats(stats, "fail", 1)
                    update_pbar_postfix(pages_pbar, stats, pbar_lock, tip="异常")

                    # 步骤7.5: 处理浏览器连接断开的致命错误
                    if is_browser_connection_error(e):
                        logger.warning(
                            format_browser_connection_error_exit(
                                thread_id, start_page, end_page, processed_count
                            )
                        )
                        browser = None  # 设为None以跳过下面的清理
                        break

        # 步骤8: 捕获顶层中断和异常
        except KeyboardInterrupt:
            logger.warning(f"线程 {thread_id} 收到用户中断信号，正在优雅退出")

        except Exception as e:
            logger.error(f"线程 {thread_id} 发生未处理的异常: {e}", exc_info=True)
            fail_count += total_pages - processed_count
            processed_count = total_pages

        # 步骤9: 兜底清理与结果构建
        finally:
            # 步骤9.1: 确定最终状态
            is_interrupted = (shutdown_event and shutdown_event.is_set()) or (
                processed_count < total_pages
            )
            status = (
                "user_interrupted"
                if is_interrupted and browser is not None
                else "completed"
            )
            if browser is None:
                status = "browser_connection_error"

            # 步骤9.2: 构建返回结果字典
            result = {
                "thread_id": thread_id,
                "start_page": start_page,
                "end_page": end_page,
                "total_processed": processed_count,
                "status": status,
                "success_count": success_count,
                "fail_count": fail_count,
            }

            # 步骤9.3: 记录最终状态日志
            if status == "user_interrupted":
                logger.warning(
                    f"线程 {thread_id} 因用户中断退出: 已完成 {processed_count}/{total_pages} 页"
                )
            elif status == "completed":
                logger.info(
                    format_thread_complete(thread_id, processed_count, total_pages)
                )

            # 步骤9.4: 清理浏览器资源
            cleanup_start_time = time.time()
            cleanup_failed = False
            if browser:
                try:
                    cleanup_browser_resources(browser, context, page, thread_id, logger)
                except Exception as cleanup_error:
                    cleanup_failed = True
                    logger.warning(
                        format_cleanup_browser_resources_error(thread_id, cleanup_error)
                    )

            # 步骤9.5: 记录清理耗时并附加到结果中
            cleanup_duration_ms = int((time.time() - cleanup_start_time) * 1000)
            result["cleanup_duration_ms"] = cleanup_duration_ms
            result["cleanup_failed"] = cleanup_failed
            if cleanup_duration_ms > 1000:
                logger.warning(
                    f"线程 {thread_id} 资源清理耗时较长: {cleanup_duration_ms}ms"
                )

        return result
