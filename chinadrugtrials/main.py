"""药品临床试验数据抓取主程序

提供药品临床试验网站的数据抓取功能，
支持多线程并发抓取、页面保存、详情页导航等功能。
"""

import os
import sys
import time

from playwright.sync_api import sync_playwright

# 必须在导入 tools 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import utils  # noqa: E402
from tools.browser import (
    create_browser,
    create_browser_context,
    create_browser_page,
)  # noqa: E402
from tools.thread import calculate_thread_tasks, run_thread_pool_tasks  # noqa: E402

# isort: on


def process_pages_range(start_page: int, end_page: int, thread_id: int) -> dict:
    """
    处理指定范围的页面

    Args:
        start_page: 起始页面号
        end_page: 结束页面号
        thread_id: 线程ID

    Returns:
        dict: 处理结果
    """
    print(f"线程 {thread_id} 开始处理：第 {start_page} 到 {end_page} 页")

    # 在线程中创建独立的 playwright 实例
    with sync_playwright() as playwright:
        # 用统一browser工具初始化浏览器
        browser = create_browser(playwright)
        context = create_browser_context(browser)

        try:
            # 直接创建页面
            page = create_browser_page(context)

            # 导航到详情页
            detail_page = utils.navigate_to_detail_page(page)

            # 跳转到开始页面
            utils.go_to_next_trial(detail_page, start_page)

            total_pages = end_page - start_page + 1
            processed_count = 0

            # 循环处理页面
            for i in range(start_page, end_page + 1):
                try:
                    # 获取文件名
                    filename = utils.get_filename(detail_page)

                    # 获取状态文本
                    status_text = utils.get_status_text(detail_page)

                    # 保存文件，传入线程信息
                    utils.save_page(
                        detail_page,
                        filename,
                        status_text,
                        thread_id=thread_id,
                        current_index=i,
                        total_count=total_pages,
                    )

                    processed_count += 1

                    # 如果不是最后一页，跳转到下一个
                    if i < end_page:
                        next_page_num = i + 1
                        utils.go_to_next_trial(detail_page, next_page_num)

                except (TimeoutError, RuntimeError, ValueError) as e:
                    print(f"线程 {thread_id} 处理第 {i} 页时出错: {e}")
                    # 继续处理下一页
                    if i < end_page:
                        try:
                            utils.go_to_next_trial(detail_page, i + 1)
                        except (TimeoutError, RuntimeError, ValueError):
                            pass

                # 每处理10页报告一次进度
                if processed_count % 10 == 0:
                    print(
                        f"线程 {thread_id} 进度：已处理 {processed_count}/{total_pages} 页"
                    )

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


def main():
    """主函数

    从用户输入获取总页面数和线程数量，使用多线程并发抓取数据，
    并显示处理进度和结果统计。
    """
    # 必须输入总页面数
    total_pages_input = input("请输入总页面数: ").strip()
    if not total_pages_input.isdigit() or int(total_pages_input) <= 0:
        print("[错误] 必须输入大于0的总页面数！")
        return
    total_pages = int(total_pages_input)

    # 必须输入线程数
    thread_count_input = input("请输入线程数量: ").strip()
    if not thread_count_input.isdigit() or not (1 <= int(thread_count_input) <= 100):
        print("[错误] 线程数量必须为1-100之间的数字！")
        return
    thread_count = int(thread_count_input)

    # 使用公共线程库分配任务
    tasks = calculate_thread_tasks(total_pages, thread_count)

    print(f"总页面数: {total_pages}")
    print(f"线程数量: {thread_count}")
    print(f"平均每个线程处理: {total_pages // thread_count} 页")
    print(f"多余页面分配: {total_pages % thread_count} 页")
    print("\n任务分配详情：")
    for i, (start, end) in enumerate(tasks, 1):
        print(f"  线程 {i}: 第 {start} 到 {end} 页 (共 {end - start + 1} 页)")
    print()

    thread_args = [(start, end, i + 1) for i, (start, end) in enumerate(tasks)]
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


if __name__ == "__main__":
    main()
