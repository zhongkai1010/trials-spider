"""CHICTR 数据抓取主程序

提供中国临床试验注册中心（CHICTR）网站的数据抓取功能，
支持多线程并发抓取、表格数据提取、文件安全写入等功能。
"""

import html
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import List, Tuple

from playwright.sync_api import Playwright, sync_playwright

# 文件写入锁，确保多线程安全写入
file_lock = threading.Lock()
# 输出文件路径（相对于项目根目录）
project_root = Path(__file__).parent.parent
OUTPUT_FILE = str(project_root / "spiders" / "ctr" / "chictr_output.txt")


def write_to_file(lines: List[str]):
    """
    将整页数据一次性写入文件（线程安全）

    Args:
        lines: 要写入的行列表（整页的数据）
    """
    if not lines:
        return

    with file_lock:
        try:
            with open(OUTPUT_FILE, "a", encoding="utf-8") as f:
                # 一次性写入整页的所有行
                content = "\n".join(lines) + "\n"
                f.write(content)
        except (OSError, PermissionError) as e:
            print(f"写入文件出错: {e}", flush=True)


def create_browser_context(playwright: Playwright):
    """
    创建浏览器和上下文

    Args:
        playwright: Playwright 对象

    Returns:
        tuple: (browser, context) 浏览器和上下文对象
    """
    # 配置浏览器参数 - 模拟真实浏览器
    browser = playwright.chromium.launch(
        headless=True,  # 无头模式，后台运行
        args=[
            "--disable-blink-features=AutomationControlled",  # 移除自动化标识
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--disable-setuid-sandbox",
        ],
    )

    # 创建浏览器上下文 - 模拟真实用户环境
    context = browser.new_context(
        viewport={"width": 1920, "height": 1080},  # 设置视口大小
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",  # 真实 User-Agent
        locale="zh-CN",  # 设置语言
        timezone_id="Asia/Shanghai",  # 设置时区
        permissions=["geolocation"],  # 允许地理位置（部分网站需要）
        java_script_enabled=True,  # 启用 JavaScript
        accept_downloads=True,  # 允许下载
    )

    # 在上下文中添加额外的 headers，模拟真实浏览器请求
    context.add_init_script(
        """
        // 移除 webdriver 标识
        Object.defineProperty(navigator, 'webdriver', {
            get: () => undefined
        });
        
        // 修改 navigator.plugins 长度
        Object.defineProperty(navigator, 'plugins', {
            get: () => [1, 2, 3, 4, 5]
        });
        
        // 修改 Chrome 对象
        window.chrome = {
            runtime: {}
        };
        
        // 修改 permissions
        const originalQuery = window.navigator.permissions.query;
        window.navigator.permissions.query = (parameters) => (
            parameters.name === 'notifications' ?
                Promise.resolve({ state: Notification.permission }) :
                originalQuery(parameters)
        );
    """
    )

    return browser, context


def create_browser_page(context):
    """
    初始化浏览器页面

    Args:
        context: Playwright 浏览器上下文

    Returns:
        Page: 配置好的页面对象
    """
    # 创建新页面
    page = context.new_page()

    # 设置额外的请求头
    page.set_extra_http_headers(
        {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
        }
    )

    return page


def clean_text(text: str) -> str:
    """
    清理文本内容：去除首尾空格，处理 HTML 特殊字符

    Args:
        text: 原始文本

    Returns:
        str: 清理后的文本
    """
    if not text:
        return ""

    # 去除首尾空格
    cleaned = text.strip()

    # 处理 HTML 特殊字符
    cleaned = html.unescape(cleaned)

    # 替换多个连续空格为单个空格
    cleaned = re.sub(r"\s+", " ", cleaned)

    return cleaned


def extract_row_data(cells) -> dict:
    """
    从表格行中提取数据

    Args:
        cells: 单元格列表

    Returns:
        dict: 包含注册号、注册题目、机构、ID、研究类型、注册时间的字典
    """
    processed_cells = []
    for i, cell in enumerate(cells, 1):
        # 直接提取单元格内所有文本（包括所有子元素的文本）
        cell_text = cell.text_content(timeout=3000)
        # 清理文本：去除首尾空格，处理 HTML 特殊字符
        cleaned_text = clean_text(cell_text)

        # 第三列需要拆分（按空格拆分，最后一部分是机构），同时获取ID
        if i == 3:
            # 获取a标签的href链接并提取ID
            proj_id = ""
            try:
                a_element = cell.locator("a").first
                if a_element.count() > 0:
                    href = a_element.get_attribute("href", timeout=3000) or ""
                    # 从 showproj.html?proj=293394 中提取 293394
                    if "?proj=" in href:
                        proj_id = href.split("?proj=")[1].split("&")[0]
            except (TimeoutError, AttributeError, ValueError):
                pass

            parts = cleaned_text.split()
            if len(parts) > 1:
                # 机构是最后一部分
                institution = parts[-1]
                # 注册题目是前面的部分
                title = " ".join(parts[:-1])
                processed_cells.extend([title, institution, proj_id])
            else:
                processed_cells.extend([cleaned_text, "", proj_id])
        else:
            processed_cells.append(cleaned_text)

    return {
        "registration_number": processed_cells[1],
        "research_title": processed_cells[2],
        "institution": processed_cells[3],
        "id": processed_cells[4] if len(processed_cells) > 4 else "",
        "research_type": processed_cells[5],
        "registration_time": processed_cells[6],
    }


def format_output(data: dict) -> str:
    """
    格式化输出数据

    Args:
        data: 包含注册号、注册题目、机构、ID、研究类型、注册时间的字典

    Returns:
        str: 格式化后的字符串
    """
    proj_id = data.get("id", "")
    id_part = f" ID：{proj_id}" if proj_id else ""
    return f"注册号：{data['registration_number']} 注册题目：{data['research_title']} 机构：{data['institution']}{id_part} 研究类型：{data['research_type']} 注册时间：{data['registration_time']}"


def load_page(
    page, page_num: int, base_url: str = "https://www.chictr.org.cn/searchproj.html"
):
    """
    加载指定页面的内容

    Args:
        page: Playwright 页面对象
        page_num: 页码
        base_url: 基础 URL
    """
    url = f"{base_url}?page={page_num}"
    page.goto(url)
    page.wait_for_load_state("networkidle")
    time.sleep(1)


def get_total_count(page):
    """
    获取总记录数和总页数

    Args:
        page: Playwright 页面对象

    Returns:
        tuple: (total_count, total_page)
    """
    total_count_element = page.locator("#data-total")
    total_count = int(total_count_element.text_content())
    print(f"总数: {total_count}", flush=True)

    total_page = total_count // 10 + 1
    print(f"总分页数: {total_page}", flush=True)

    return total_count, total_page


def get_table_rows(page):
    """
    获取表格行元素

    Args:
        page: Playwright 页面对象

    Returns:
        tuple: (rows_element, rows_count)
    """
    table_element = page.locator(
        "body > div.pc-wrap > div > div.retrieve-box.p10 > table"
    )

    # 等待表格加载
    table_element.wait_for(state="visible", timeout=10000)

    rows_element = table_element.locator("tbody > tr")
    rows_count = rows_element.count()

    return rows_element, rows_count


def process_table_rows(rows_element, rows_count) -> List[str]:
    """
    处理表格所有行

    Args:
        rows_element: 行元素定位器
        rows_count: 总行数

    Returns:
        List[str]: 所有行的格式化输出列表
    """
    output_lines = []
    # 从第2行开始处理（跳过表头）
    for row_num in range(2, rows_count + 1):
        try:
            row_element = rows_element.nth(row_num - 1)

            # 等待行元素可见
            row_element.wait_for(state="visible", timeout=5000)

            # 获取该行的所有文本内容
            cells = row_element.locator("td").all()

            # 提取行数据
            row_data = extract_row_data(cells)

            # 格式化输出
            output = format_output(row_data)
            output_lines.append(output)
            print(output, flush=True)

        except (TimeoutError, AttributeError, ValueError, RuntimeError) as e:
            print(f"处理第 {row_num} 行时出错: {e}", flush=True)
            continue

    return output_lines


def calculate_thread_tasks(
    start_page: int, end_page: int, thread_count: int
) -> List[Tuple[int, int]]:
    """
    计算每个线程处理的任务范围

    Args:
        start_page: 开始页数
        end_page: 结束页数
        thread_count: 线程数量

    Returns:
        List[Tuple[int, int]]: [(start_page, end_page), ...] 每个线程的起始和结束页面
    """
    total_pages = end_page - start_page + 1
    pages_per_thread = total_pages // thread_count
    remaining_pages = total_pages % thread_count

    tasks = []
    current_page = start_page

    for i in range(thread_count):
        # 如果有剩余页面，前面的线程多分配一个
        end = current_page + pages_per_thread - 1
        if i < remaining_pages:
            end += 1

        tasks.append((current_page, end))
        current_page = end + 1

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
    print(f"线程 {thread_id} 开始处理：第 {start_page} 到 {end_page} 页", flush=True)

    # 在线程中创建独立的 playwright 实例
    with sync_playwright() as playwright:
        # 创建浏览器和上下文
        browser, context = create_browser_context(playwright)

        try:
            # 创建页面
            page = create_browser_page(context)

            total_pages = end_page - start_page + 1
            processed_count = 0

            # 循环处理页面
            for page_num in range(start_page, end_page + 1):
                try:
                    # 加载指定页面
                    load_page(page, page_num)

                    # 获取表格行
                    rows_element, rows_count = get_table_rows(page)

                    # 处理所有行，获取输出列表
                    output_lines = process_table_rows(rows_element, rows_count)

                    # 将本页的所有行输出写入文件
                    if output_lines:
                        write_to_file(output_lines)

                    processed_count += 1

                except (TimeoutError, RuntimeError, ValueError) as e:
                    print(
                        f"线程 {thread_id} 处理第 {page_num} 页时出错: {e}", flush=True
                    )
                    continue

                # 每处理10页报告一次进度
                if processed_count % 10 == 0:
                    print(
                        f"线程 {thread_id} 进度：已处理 {processed_count}/{total_pages} 页",
                        flush=True,
                    )

            result = {
                "thread_id": thread_id,
                "start_page": start_page,
                "end_page": end_page,
                "total_processed": processed_count,
                "status": "completed",
            }

            print(
                f"线程 {thread_id} 完成：处理了 {processed_count}/{total_pages} 页",
                flush=True,
            )
            return result

        finally:
            # 清理资源
            try:
                context.close()
                browser.close()
            except Exception:  # pylint: disable=broad-except
                # 资源清理时不应中断程序，需要捕获所有异常
                pass


# 主函数
def main():
    # 用户输入
    try:
        start_page_input = input("请输入开始页数（默认: 1）: ").strip()
        START_PAGE = int(start_page_input) if start_page_input else 1
    except ValueError:
        print("输入无效，使用默认值: 1")
        START_PAGE = 1

    try:
        end_page_input = input("请输入结束页数（默认: 10）: ").strip()
        END_PAGE = int(end_page_input) if end_page_input else 10
    except ValueError:
        print("输入无效，使用默认值: 10")
        END_PAGE = 10

    try:
        thread_count_input = input("请输入线程数量（默认: 5）: ").strip()
        THREAD_COUNT = int(thread_count_input) if thread_count_input else 5
    except ValueError:
        print("输入无效，使用默认值: 5")
        THREAD_COUNT = 5

    # 验证输入
    if START_PAGE <= 0:
        print("开始页数必须大于0，使用默认值: 1")
        START_PAGE = 1
    if END_PAGE < START_PAGE:
        print(f"错误：结束页数({END_PAGE})不能小于开始页数({START_PAGE})")
        print("程序终止，请重新运行并输入正确的页数范围")
        return
    if THREAD_COUNT <= 0 or THREAD_COUNT > 100:
        print("线程数量必须在1-100之间，使用默认值: 5")
        THREAD_COUNT = 5

    # 清空输出文件（开始新的写入）
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("")  # 清空文件内容
    print(f"输出文件已初始化: {OUTPUT_FILE}", flush=True)

    # 计算每个线程处理的任务范围
    tasks = calculate_thread_tasks(START_PAGE, END_PAGE, THREAD_COUNT)

    total_pages = END_PAGE - START_PAGE + 1
    print(f"开始页数: {START_PAGE}")
    print(f"结束页数: {END_PAGE}")
    print(f"总页数: {total_pages}")
    print(f"线程数量: {THREAD_COUNT}")
    print(f"平均每个线程处理: {total_pages // THREAD_COUNT} 页")
    print(f"多余页面分配: {total_pages % THREAD_COUNT} 页")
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
            except (ValueError, RuntimeError, TimeoutError) as e:
                print(f"任务执行出错: {e}", flush=True)

    end_time = time.time()

    # 打印汇总信息
    print("\n=== 处理完成 ===")
    print(f"总耗时: {end_time - start_time:.2f} 秒")
    print("处理结果:")
    for result in sorted(results, key=lambda x: x["thread_id"]):
        print(
            f"  线程 {result['thread_id']}: 第 {result['start_page']}-{result['end_page']} 页，处理了 {result['total_processed']} 页"
        )

    total_processed = sum(r["total_processed"] for r in results)
    print(f"\n总共处理: {total_processed} 页")
    print(f"所有数据已保存到文件: {OUTPUT_FILE}")


# 运行程序
if __name__ == "__main__":
    main()

