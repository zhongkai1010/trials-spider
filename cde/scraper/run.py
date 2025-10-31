"""CDE 数据抓取程序

从配置信息中读取抓取任务配置，使用多线程并发抓取数据，
并显示处理进度和结果统计。
"""

import os
import random
import re
import sys
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

from playwright.sync_api import Page, sync_playwright

# 必须在导入 tools 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from tools.browser import create_browser, create_browser_context, create_browser_page
from tools.thread import calculate_thread_tasks, run_thread_pool_tasks

# isort: on


# =============================================================================
# 工具函数（来自 chinadrugtrials/utils.py）
# =============================================================================


def get_filename(page: Page) -> str:
    """
    获取并格式化文件名

    Args:
        page: Playwright 页面对象

    Returns:
        str: 格式化后的文件名，已去除特殊字符
    """
    all_elements = page.locator(
        "#collapseTwo > div > table:nth-child(2) > tbody > tr:nth-child(1) > td"
    ).all()

    for elem in all_elements:
        text = elem.text_content()
        filename = text.strip()

        # 清理文件名，去除特殊字符
        filename = filename.replace("/", "-").replace("\\", "-").replace(":", "-")
        filename = filename.replace("*", "-").replace("?", "-").replace('"', "-")
        filename = filename.replace("<", "-").replace(">", "-").replace("|", "-")
        filename = filename.strip()[:100]  # 限制文件名长度

        return filename
    return ""


def get_status_text(page: Page) -> str:
    """
    获取状态文本

    Args:
        page: Playwright 页面对象

    Returns:
        str: 格式化的状态文本，如 "第 1 个试验/共 32131 个试验"
    """
    toolbar_selector = "#toolbar_top > div"
    toolbar_elements = page.locator(toolbar_selector).all()

    for elem in toolbar_elements:
        text = elem.text_content()
        # 清理文本：去除首尾空白和HTML特殊字符
        if text:
            text = text.strip()
            # 替换HTML非断行空格等特殊字符
            text = re.sub(r"[\u00A0\u2000-\u200F]", " ", text)  # 替换各种空白字符
            text = re.sub(r"\s+", " ", text)  # 多个空白字符替换为单个空格
            text = text.strip()  # 再次去除首尾空白

            # 提取数字信息：例如从"目前是第 1 个试验/共 32131 个试验 下一个试验"中提取
            # 匹配"第 X 个试验/共 Y 个试验"的模式
            match = re.search(r"第\s*(\d+)\s*个试验\D*共\s*(\d+)\s*个试验", text)
            if match:
                current_num = match.group(1)
                total_num = match.group(2)
                status_text = f"第 {current_num} 个试验/共 {total_num} 个试验"
                return status_text
    return ""


def save_page(
    page: Page,
    filename: str,
    status_text: str,
    save_dir: str,
    thread_id: Optional[int] = None,
    current_index: Optional[int] = None,
    total_count: Optional[int] = None,
) -> str:
    """
    保存页面内容到文件

    Args:
        page: Playwright 页面对象
        filename: 文件名（不含扩展名）
        status_text: 状态文本
        save_dir: 保存目录路径（相对路径或绝对路径）
        thread_id: 线程ID
        current_index: 当前索引
        total_count: 总数

    Returns:
        str: 保存的文件路径
    """
    # 确保保存目录存在
    save_path = Path(save_dir)
    save_path.mkdir(parents=True, exist_ok=True)

    # 获取页面源码并保存
    page_content = page.content()
    filepath = save_path / f"{filename}.html"

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(page_content)

    # 打印状态信息和文件路径
    if thread_id is not None and current_index is not None and total_count is not None:
        print(
            f"线程 {thread_id} 处理到第 {current_index} 个，共 {total_count} 个，"
            f"页面已保存到: {filepath}"
        )
    else:
        print(f"{status_text}，页面已保存到: {filepath}")

    return str(filepath)


def navigate_to_detail_page(page: Page, target_url: str) -> Page:
    """
    访问目标网站，导航到详情页

    Args:
        page: Playwright 页面对象
        target_url: 目标网站的URL

    Returns:
        Page: 详情页页面对象
    """
    # 访问目标网站
    page.goto(target_url, wait_until="networkidle", timeout=60000)
    page.wait_for_load_state("networkidle")
    time.sleep(random.uniform(1, 2))

    # 获取指定的 tr 元素
    row = page.locator(
        "body > main > div:nth-child(2) > div > div > div > div > "
        "div.paddingSide15 > table > tbody > tr:nth-child(2)"
    )

    # 等待元素可见
    row.wait_for(state="visible", timeout=5000)

    # 获取该元素内的 a 标签
    link = row.locator("a").first

    # 等待新页面打开（链接使用 target="_blank"）
    with page.context.expect_page() as new_page_info:
        link.click()

    new_page = new_page_info.value

    # 等待新页面加载完成
    new_page.wait_for_load_state("networkidle")
    time.sleep(2)  # 增加等待时间

    return new_page


def go_to_next_trial(page: Page, page_num: int) -> None:
    """
    跳转到指定的试验页面

    Args:
        page: Playwright 页面对象
        page_num: 目标页面序号
    """
    # 等待 gotopage 函数加载完成
    max_retries = 10
    for retry in range(max_retries):
        try:
            # 检查 gotopage 函数是否存在
            result = page.evaluate("typeof gotopage !== 'undefined'")
            if result:
                # 执行 gotopage(page_num) 脚本
                page.evaluate(f"gotopage({page_num})")
                break
            else:
                if retry < max_retries - 1:
                    time.sleep(0.5)  # 等待0.5秒后重试
                else:
                    raise Exception("gotopage 函数未在页面上找到")
        except Exception as e:
            if retry < max_retries - 1:
                print(f"尝试 {retry + 1}/{max_retries}: {e}, 等待后重试...")
                time.sleep(0.5)
            else:
                raise Exception(f"无法调用 gotopage({page_num}): {e}")

    # 等待页面加载完成
    page.wait_for_load_state("networkidle")
    time.sleep(1)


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
        context = create_browser_context(
            browser,
            viewport_width=config.get("viewport_width", 1920),
            viewport_height=config.get("viewport_height", 1080),
            user_agent=config.get("user_agent"),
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

            # 跳转到开始页面
            if start_page > 1:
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
