"""CDE 数据抓取任务处理模块

提供线程级别的页面处理逻辑，包括页面抓取、文件保存等功能。
"""

import os
import sys
from pathlib import Path
from typing import Dict

from playwright.sync_api import sync_playwright  # type: ignore

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.browser import create_browser, create_browser_context, create_browser_page

from spiders.cde.scraper.utils import (
    format_page_error,
    format_page_saved,
    format_thread_complete,
    format_thread_start,
    get_filename,
    go_to_next_trial,
    navigate_to_detail_page,
    save_page,
)

logger = logging.getLogger(__name__)


def process_pages_range(
    start_page: int,
    end_page: int,
    thread_id: int,
    config: Dict,
) -> dict:
    """处理指定范围的页面

    Args:
        start_page: 起始页面号
        end_page: 结束页面号
        thread_id: 线程ID
        config: 配置信息字典

    Returns:
        dict: 处理结果
    """
    logger.info(format_thread_start(thread_id, start_page, end_page))

    # 在线程中创建独立的 playwright 实例
    with sync_playwright() as playwright:
        # 从配置中读取抓取任务配置（包含浏览器配置）
        scraper_config = config.get("scraper", {})
        headless = scraper_config.get("headless", True)
        slow_mo = scraper_config.get("slow_mo", 500)

        # 用统一browser工具初始化浏览器
        browser = create_browser(playwright, headless=headless, slow_mo=slow_mo)

        # 创建浏览器上下文
        user_agent = scraper_config.get("user_agent")
        context = create_browser_context(
            browser,
            viewport_width=scraper_config.get("viewport_width", 1920),
            viewport_height=scraper_config.get("viewport_height", 1080),
            user_agent=user_agent if user_agent else None,  # type: ignore
            locale=scraper_config.get("locale", "zh-CN"),
            timezone_id=scraper_config.get("timezone", "Asia/Shanghai"),
            permissions=scraper_config.get("permissions", ["geolocation"]),
        )

        try:
            # 从配置中读取目标URL和保存目录（路径已在 config.py 中处理为绝对路径的 Path 对象）
            target_url = scraper_config.get("target_url", "")
            save_dir = scraper_config.get("save_dir")
            page_timeout = scraper_config.get("page_timeout", 30) * 1000  # 转换为毫秒

            # 直接创建页面
            page = create_browser_page(context)

            # 导航到详情页
            detail_page = navigate_to_detail_page(page, target_url)

            # 跳转到配置的起始页面
            go_to_next_trial(detail_page, start_page)

            total_pages = end_page - start_page + 1
            processed_count = 0

            # 循环处理页面
            for i in range(start_page, end_page + 1):
                try:
                    # 设置页面超时
                    detail_page.set_default_timeout(page_timeout)

                    # 获取文件名
                    filename = get_filename(detail_page)

                    # 保存文件
                    filepath = save_page(
                        detail_page,
                        filename,
                        save_dir,
                    )

                    # 确保 filepath 是绝对路径
                    filepath_abs = str(Path(filepath).resolve())

                    # 记录处理信息（使用绝对路径）
                    logger.info(
                        format_page_saved(
                            thread_id, start_page, end_page, i, filepath_abs
                        )
                    )

                    processed_count += 1

                    # 如果不是最后一页，跳转到下一个
                    if i < end_page:
                        next_page_num = i + 1
                        go_to_next_trial(detail_page, next_page_num)

                except (TimeoutError, RuntimeError, ValueError) as e:
                    logger.error(format_page_error(thread_id, i, e))
                    # 继续处理下一页
                    if i < end_page:
                        try:
                            go_to_next_trial(detail_page, i + 1)
                        except (TimeoutError, RuntimeError, ValueError):
                            pass

            result = {
                "thread_id": thread_id,
                "start_page": start_page,
                "end_page": end_page,
                "total_processed": processed_count,
                "status": "completed",
            }

            logger.info(format_thread_complete(thread_id, processed_count, total_pages))
            return result

        finally:
            # 清理资源
            try:
                context.close()
                browser.close()
            except Exception:  # pylint: disable=broad-except
                # 资源清理时不应中断程序，需要捕获所有异常
                pass
