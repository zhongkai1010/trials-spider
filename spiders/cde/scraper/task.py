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
    # 步骤1: 记录线程开始处理的日志信息
    logger.info(format_thread_start(thread_id, start_page, end_page))

    # 步骤2: 在线程中创建独立的 playwright 实例（确保线程安全）
    with sync_playwright() as playwright:
        # 步骤3: 从配置中读取抓取任务配置（包含浏览器配置）
        scraper_config = config.get("scraper", {})
        headless = scraper_config.get("headless", True)
        slow_mo = scraper_config.get("slow_mo", 500)

        # 步骤4: 使用统一browser工具初始化浏览器实例
        browser = create_browser(playwright, headless=headless, slow_mo=slow_mo)

        # 步骤5: 创建浏览器上下文，配置视口、User-Agent、语言环境等参数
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
            # 步骤6: 从配置中读取目标URL和保存目录（路径已在 config.py 中处理为绝对路径的 Path 对象）
            target_url = scraper_config.get("target_url", "")
            save_dir = scraper_config.get("save_dir")
            page_timeout = scraper_config.get("page_timeout", 30) * 1000  # 转换为毫秒

            # 步骤7: 创建浏览器页面对象
            page = create_browser_page(context)

            # 步骤8: 导航到详情页（目标URL）
            detail_page = navigate_to_detail_page(page, target_url)

            # 步骤9: 跳转到配置的起始页面
            go_to_next_trial(detail_page, start_page)

            # 步骤10: 计算总页面数和初始化处理计数器
            total_pages = end_page - start_page + 1
            processed_count = 0

            # 步骤11: 循环处理每一页（从 start_page 到 end_page）
            for i in range(start_page, end_page + 1):
                try:
                    # 步骤12: 设置页面超时时间
                    detail_page.set_default_timeout(page_timeout)

                    # 步骤13: 从页面中提取文件名（通过页面元素定位）
                    filename = get_filename(detail_page)

                    # 步骤14: 保存页面内容到文件
                    filepath = save_page(
                        detail_page,
                        filename,
                        save_dir,
                    )

                    # 步骤15: 确保 filepath 是绝对路径（用于日志记录）
                    filepath_abs = str(Path(filepath).resolve())

                    # 步骤16: 记录页面保存成功的日志信息（使用绝对路径）
                    logger.info(
                        format_page_saved(
                            thread_id, start_page, end_page, i, filepath_abs
                        )
                    )

                    # 步骤17: 增加成功处理计数
                    processed_count += 1

                    # 步骤18: 如果不是最后一页，跳转到下一页继续处理
                    if i < end_page:
                        next_page_num = i + 1
                        go_to_next_trial(detail_page, next_page_num)

                except (TimeoutError, RuntimeError, ValueError) as e:
                    # 步骤19: 捕获页面处理异常，记录错误日志
                    logger.error(format_page_error(thread_id, i, e))
                    # 步骤20: 继续处理下一页（即使当前页失败）
                    if i < end_page:
                        try:
                            go_to_next_trial(detail_page, i + 1)
                        except (TimeoutError, RuntimeError, ValueError):
                            pass

            # 步骤21: 构建处理结果字典，包含线程ID、页面范围、处理数量等
            result = {
                "thread_id": thread_id,
                "start_page": start_page,
                "end_page": end_page,
                "total_processed": processed_count,
                "status": "completed",
            }

            # 步骤22: 记录线程完成处理的日志信息
            logger.info(format_thread_complete(thread_id, processed_count, total_pages))
            return result

        finally:
            # 步骤23: 清理资源（关闭浏览器上下文和浏览器实例）
            try:
                context.close()
                browser.close()
            except Exception:  # pylint: disable=broad-except
                # 资源清理时不应中断程序，需要捕获所有异常
                pass
