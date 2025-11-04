"""CDE 数据抓取程序

从配置信息中读取抓取任务配置，使用多线程并发抓取数据，
并显示处理进度和结果统计。
"""

import os
import sys
from pathlib import Path
from typing import Dict

from playwright.sync_api import sync_playwright  # type: ignore

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from common.browser import create_browser, create_browser_context, create_browser_page
from common.file import get_full_path
from common.thread import calculate_page_range_tasks, run_thread_pool_tasks

# 导入辅助函数
from spiders.cde.scraper.utils import (
    get_filename,
    go_to_next_trial,
    navigate_to_detail_page,
    save_page,
)

# isort: on


# =============================================================================
# 主函数
# =============================================================================


def process_pages_range(
    start_page: int,
    end_page: int,
    thread_id: int,
    config: Dict,
) -> dict:
    """
    处理指定范围的页面

    Args:
        start_page: 起始页面号
        end_page: 结束页面号
        thread_id: 线程ID
        config: 配置信息字典

    Returns:
        dict: 处理结果
    """
    print(f"线程 {thread_id} 开始处理：第 {start_page} 到 {end_page} 项")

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
            # 从配置中读取目标URL和保存目录
            target_url = scraper_config.get("target_url", "")
            save_dir = scraper_config.get("save_dir", "spiders/cde/files")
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

                    # 获取格式化宽度（如果存在）
                    format_width = scraper_config.get("_format_width", {})
                    thread_id_width = format_width.get("thread_id", len(str(thread_id)))
                    page_range_width = format_width.get(
                        "page_range", len(f"{start_page}-{end_page}")
                    )
                    current_page_width = format_width.get(
                        "current_page", len(str(end_page))
                    )

                    # 格式化打印信息，保持对齐
                    # 【线程 X】部分：右对齐，保证宽度一致
                    thread_str = f"【线程 {thread_id:>{thread_id_width}}】"
                    # 【A-B】部分：保持内容左对齐，总宽度一致
                    page_range_content = f"{start_page}-{end_page}"
                    page_range_str = f"【{page_range_content:<{page_range_width}}】"
                    # 【C】部分：右对齐，保证宽度一致
                    current_page_str = f"【{i:>{current_page_width}}】"

                    # 打印处理信息（使用绝对路径）
                    print(
                        f"处理{thread_str}{page_range_str}{current_page_str} 页面已保存到: {filepath_abs}"
                    )

                    processed_count += 1

                    # 如果不是最后一页，跳转到下一个
                    if i < end_page:
                        next_page_num = i + 1
                        go_to_next_trial(detail_page, next_page_num)

                except (TimeoutError, RuntimeError, ValueError) as e:
                    print(f"线程 {thread_id} 处理第 {i} 页时出错: {e}")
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

            print(f"线程 {thread_id} 完成：处理了 {processed_count}/{total_pages} 页")
            return result

        finally:
            # 清理资源
            try:
                context.close()
                browser.close()
            except Exception:  # pylint: disable=broad-except
                # 资源清理时不应中断程序，需要捕获所有异常
                pass


def run(config: Dict):
    """运行抓取任务

    从配置信息中读取抓取任务配置，使用多线程并发抓取数据，
    并显示处理进度和结果统计。

    Args:
        config: 配置信息字典，包含以下字段：
            - start_page: 起始页数
            - end_page: 结束页数
            - max_workers: 线程处理最多个数
            - target_url: 目标URL（可选）
            - save_dir: 保存目录
            - request_delay: 请求延迟（毫秒）
            - page_timeout: 页面超时（秒）
            - headless: 是否无头模式
            - slow_mo: 操作延迟（毫秒）
            - viewport_width: 视口宽度
            - viewport_height: 视口高度
            - user_agent: User-Agent（可选）
            - locale: 语言环境
            - timezone: 时区
            - permissions: 权限列表
            - browser相关配置（视口、User-Agent、语言环境、时区、权限等）
    """
    # 从配置中读取抓取任务配置（配置已在主函数中验证）
    scraper_config = config.get("scraper", {})
    start_page = scraper_config.get("start_page", 1)
    end_page = scraper_config.get("end_page", 100)
    max_workers = scraper_config.get("max_workers", 5)

    # 计算总页面数
    total_pages = end_page - start_page + 1

    # 使用新函数按起始页和结束页分配任务
    tasks = calculate_page_range_tasks(start_page, end_page, max_workers)

    print(f"总页面数: {total_pages}")
    print(f"线程数量: {max_workers}")
    print(f"平均每个线程处理: {total_pages // max_workers} 页")
    print(f"多余页面分配: {total_pages % max_workers} 页")

    # 打印文件保存路径（与实际保存路径保持一致）
    save_dir = scraper_config.get("save_dir", "spiders/cde/files")
    # 使用公共文件库获取完整路径
    save_path = get_full_path(save_dir)

    print(f"\n文件保存路径: {save_path}")

    print("\n任务分配详情：")
    for i, (start, end) in enumerate(tasks, 1):
        print(f"  线程 {i}: 第 {start} 到 {end} 项 (共 {end - start + 1} 项)")
    print("\n开始执行抓取任务...")

    # 计算格式化所需的宽度（用于对齐）
    # 线程ID的最大宽度
    thread_id_width = len(str(max_workers))
    # 页面范围的最大宽度（如 "16-30" 的长度）
    page_range_width = max(len(f"{start}-{end}") for start, end in tasks)
    # 当前页数的最大宽度
    current_page_width = len(str(end_page))

    # 将格式化宽度存储在全局变量或通过配置传递（这里使用 config 字典传递）
    scraper_config["_format_width"] = {
        "thread_id": thread_id_width,
        "page_range": page_range_width,
        "current_page": current_page_width,
    }

    # 构建线程参数，传入配置信息
    thread_args = [(start, end, i + 1, config) for i, (start, end) in enumerate(tasks)]
    run_thread_pool_tasks(
        thread_args,
        process_pages_range,
        max_workers=max_workers,
    )
