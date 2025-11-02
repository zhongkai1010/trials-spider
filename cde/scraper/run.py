"""CDE 数据抓取程序

从配置信息中读取抓取任务配置，使用多线程并发抓取数据，
并显示处理进度和结果统计。
"""

import os
import sys
import time
from typing import Dict

from playwright.sync_api import sync_playwright  # type: ignore

# 必须在导入 tools 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from tools.browser import create_browser, create_browser_context, create_browser_page
from tools.thread import calculate_page_range_tasks, run_thread_pool_tasks

# 导入辅助函数
from cde.scraper.utils import (
    get_filename,
    get_status_text,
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
    print(f"线程 {thread_id} 开始处理：第 {start_page} 到 {end_page} 页")

    # 在线程中创建独立的 playwright 实例
    with sync_playwright() as playwright:
        # 从配置中读取浏览器设置
        headless = config.get("headless", True)
        slow_mo = config.get("slow_mo", 500)

        # 用统一browser工具初始化浏览器
        browser = create_browser(playwright, headless=headless, slow_mo=slow_mo)

        # 创建浏览器上下文
        user_agent = config.get("user_agent")
        context = create_browser_context(
            browser,
            viewport_width=config.get("viewport_width", 1920),
            viewport_height=config.get("viewport_height", 1080),
            user_agent=user_agent if user_agent else None,  # type: ignore
            locale=config.get("locale", "zh-CN"),
            timezone_id=config.get("timezone", "Asia/Shanghai"),
            permissions=config.get("permissions", ["geolocation"]),
        )

        try:
            # 从配置中读取目标URL和保存目录
            target_url = config.get("target_url", "")
            save_dir = config.get("save_dir", "cde/files")
            page_timeout = config.get("page_timeout", 30) * 1000  # 转换为毫秒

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

                    # 获取状态文本
                    status_text = get_status_text(detail_page)

                    # 保存文件
                    save_page(
                        detail_page,
                        filename,
                        status_text,
                        save_dir,
                        thread_id=thread_id,
                        current_index=i,
                        total_count=total_pages,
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
            - thread_count: 线程数量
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
    """
    # 从配置中读取抓取任务配置（配置已在主函数中验证）
    start_page = config.get("start_page", 1)
    end_page = config.get("end_page", 100)
    thread_count = config.get("thread_count", 5)

    # 计算总页面数
    total_pages = end_page - start_page + 1

    # 使用新函数按起始页和结束页分配任务
    tasks = calculate_page_range_tasks(start_page, end_page, thread_count)

    print(f"总页面数: {total_pages}")
    print(f"线程数量: {thread_count}")
    print(f"平均每个线程处理: {total_pages // thread_count} 页")
    print(f"多余页面分配: {total_pages % thread_count} 页")
    print("\n任务分配详情：")
    for i, (start, end) in enumerate(tasks, 1):
        print(f"  线程 {i}: 第 {start} 到 {end} 页 (共 {end - start + 1} 页)")
    print()

    # 构建线程参数，传入配置信息
    thread_args = [(start, end, i + 1, config) for i, (start, end) in enumerate(tasks)]
    start_time = time.time()
    results = run_thread_pool_tasks(
        thread_args,
        process_pages_range,
        max_workers=thread_count,
    )
    end_time = time.time()

    print("\n=== 处理完成 ===")
    print(f"总耗时: {end_time - start_time:.2f} 秒")
    print("处理结果:")
    for result in results:
        print(f"  线程 {result['thread_id']}: {result['total_processed']} 页")

    total_processed = sum(r["total_processed"] for r in results)
    print(f"\n总共处理: {total_processed} 页")
