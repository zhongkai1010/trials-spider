from concurrent.futures import ThreadPoolExecutor, as_completed
import time
from typing import List, Tuple
from playwright.sync_api import sync_playwright
import utils


def calculate_thread_tasks(
    total_pages: int, thread_count: int
) -> List[Tuple[int, int]]:
    """
    计算每个线程处理的任务范围

    Args:
        total_pages: 总页面数
        thread_count: 线程数量

    Returns:
        List[Tuple[int, int]]: [(start_page, end_page), ...] 每个线程的起始和结束页面
    """
    pages_per_thread = total_pages // thread_count
    remaining_pages = total_pages % thread_count

    tasks = []
    start = 1

    for i in range(thread_count):
        # 如果有剩余页面，前面的线程多分配一个
        end = start + pages_per_thread - 1
        if i < remaining_pages:
            end += 1

        tasks.append((start, end))
        start = end + 1

    return tasks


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
        # 创建浏览器和上下文
        browser, context = utils.create_browser_context(playwright)

        try:
            # 创建页面
            page = utils.init_browser(context)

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

                except Exception as e:
                    print(f"线程 {thread_id} 处理第 {i} 页时出错: {e}")
                    # 继续处理下一页
                    if i < end_page:
                        try:
                            utils.go_to_next_trial(detail_page, i + 1)
                        except Exception:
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
            except Exception:
                pass


def main():
    # 用户输入
    try:
        total_pages_input = input("请输入总页面数（默认: 10000）: ").strip()
        TOTAL_PAGES = int(total_pages_input) if total_pages_input else 10000
    except ValueError:
        print("输入无效，使用默认值: 10000")
        TOTAL_PAGES = 10000

    try:
        thread_count_input = input("请输入线程数量（默认: 10）: ").strip()
        THREAD_COUNT = int(thread_count_input) if thread_count_input else 10
    except ValueError:
        print("输入无效，使用默认值: 10")
        THREAD_COUNT = 10

    # 验证输入
    if TOTAL_PAGES <= 0:
        print("总页面数必须大于0，使用默认值: 10000")
        TOTAL_PAGES = 10000
    if THREAD_COUNT <= 0 or THREAD_COUNT > 100:
        print("线程数量必须在1-100之间，使用默认值: 10")
        THREAD_COUNT = 10

    # 计算每个线程处理的任务范围
    tasks = calculate_thread_tasks(TOTAL_PAGES, THREAD_COUNT)

    print(f"总页面数: {TOTAL_PAGES}")
    print(f"线程数量: {THREAD_COUNT}")
    print(f"平均每个线程处理: {TOTAL_PAGES // THREAD_COUNT} 页")
    print(f"多余页面分配: {TOTAL_PAGES % THREAD_COUNT} 页")
    print("\n任务分配详情：")
    for i, (start, end) in enumerate(tasks, 1):
        print(f"  线程 {i}: 第 {start} 到 {end} 页 (共 {end - start + 1} 页)")
    print()

    # 使用线程池执行任务
    start_time = time.time()
    with ThreadPoolExecutor(max_workers=THREAD_COUNT) as executor:
        # 提交所有任务
        futures = []
        for thread_id, (start_page, end_page) in enumerate(tasks, 1):
            future = executor.submit(
                process_pages_range, start_page, end_page, thread_id
            )
            futures.append(future)

        # 等待所有任务完成并收集结果
        results = []
        for future in as_completed(futures):
            try:
                result = future.result()
                results.append(result)
            except Exception as e:
                print(f"任务执行出错: {e}")

    end_time = time.time()

    # 打印汇总信息
    print("\n=== 处理完成 ===")
    print(f"总耗时: {end_time - start_time:.2f} 秒")
    print("处理结果:")
    for result in results:
        print(f"  线程 {result['thread_id']}: {result['total_processed']} 页")

    total_processed = sum(r["total_processed"] for r in results)
    print(f"\n总共处理: {total_processed} 页")


if __name__ == "__main__":
    main()
