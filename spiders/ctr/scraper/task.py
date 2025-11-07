"""CHICTR 数据抓取任务处理模块

提供线程级别的页面处理逻辑，包括数据库写入、页面抓取等功能。
"""

import os
import sys
import time
from typing import Dict, List

from playwright.sync_api import sync_playwright

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.browser import (
    create_browser_page,
    clean_text,
)
from common.sqlite import SQLiteClient

from store import (
    insert_ctr_trials_if_not_exists,
    initialize_database,
    update_ctr_trials_is_download,
)
from spiders.ctr.scraper.utils import (
    extract_row_data,
    get_table_rows,
    format_data_insert_success,
    format_data_exists,
    format_data_insert_error,
    format_page_range_start,
    format_page_start,
    format_page_complete,
    format_page_error,
    format_page_range_complete,
    process_table_rows,
    create_browser_context_from_config,
    handle_browser_error,
    build_result,
)

logger = logging.getLogger(__name__)


def _save_page_data(
    row_data_list: List[dict],
    thread_db: SQLiteClient,
    thread_id: int,
) -> tuple[int, int]:
    """保存页面数据到数据库

    Args:
        row_data_list: 行数据列表
        thread_db: 数据库连接
        thread_id: 线程ID

    Returns:
        tuple: (成功数量, 失败数量)
    """
    success_count = 0
    error_count = 0

    for row_data in row_data_list:
        registration_number = row_data.get("registration_number", "")

        try:
            inserted = insert_ctr_trials_if_not_exists(thread_db, row_data)
            if inserted:
                success_count += 1
                logger.info(format_data_insert_success(thread_id, registration_number))
            else:
                # 数据已存在，更新 is_download = 0（表示需要重新下载）
                update_ctr_trials_is_download(
                    thread_db, registration_number, is_download=0
                )
                logger.info(format_data_exists(thread_id, registration_number))
        except Exception as e:
            error_count += 1
            logger.error(format_data_insert_error(thread_id, registration_number, e))

    return success_count, error_count


def _process_single_page(
    page,
    context,
    page_num: int,
    base_url: str,
    thread_db: SQLiteClient,
    thread_id: int,
) -> tuple[int, int]:
    """处理单个页面

    Args:
        page: Playwright 页面对象
        context: 浏览器上下文对象
        page_num: 页码
        base_url: 基础URL
        thread_db: 数据库连接
        thread_id: 线程ID

    Returns:
        tuple: (成功数量, 失败数量)
    """
    # 加载指定页面
    url = f"{base_url}?page={page_num}"
    page.goto(url)
    page.wait_for_load_state("networkidle")
    time.sleep(1)

    # 表格选择器
    table_selector = "body > div.pc-wrap > div > div.retrieve-box.p10 > table"

    # 死循环监听表格元素，最多等待5分钟
    start_time = time.time()
    timeout_seconds = 5 * 60  # 5分钟
    table_found = False
    current_page_obj = page

    logger.info(
        f"线程 {thread_id} 开始监听表格元素（页面 {page_num}），超时时间：5分钟"
    )

    while time.time() - start_time < timeout_seconds:
        try:
            # 检查当前页面的表格是否存在
            table_element = current_page_obj.locator(table_selector)

            # 尝试等待表格可见（使用较短的超时时间）
            try:
                table_element.wait_for(state="visible", timeout=2000)
                # 检查表格是否有行
                rows_element = table_element.locator("tbody > tr")
                rows_count = rows_element.count()

                if rows_count > 0:
                    # 表格存在且有数据
                    table_found = True
                    logger.info(
                        f"线程 {thread_id} 在页面 {page_num} 找到表格元素，共 {rows_count} 行"
                    )
                    break
            except Exception:
                # 表格不存在或不可见，继续监听
                pass

            # 如果当前页面没有表格，尝试切换到最后一个标签页
            if context and len(context.pages) > 1:
                last_page = context.pages[-1]
                if last_page != current_page_obj:
                    logger.info(
                        f"线程 {thread_id} 当前页面无表格，切换到最后一个标签页继续监听"
                    )
                    current_page_obj = last_page
                    # 切换到最后一个标签页
                    current_page_obj.bring_to_front()
                    time.sleep(0.5)  # 等待切换完成

            # 短暂休眠，避免CPU占用过高
            time.sleep(0.5)

        except SystemExit:
            # 停止请求，重新抛出
            raise
        except Exception as e:
            # 发生异常，记录日志但继续监听
            logger.warning(f"线程 {thread_id} 监听表格元素时发生异常：{e}，继续监听...")
            time.sleep(1)
            continue

    # 检查是否超时
    if not table_found:
        # 超时
        elapsed_time = time.time() - start_time
        logger.error(
            f"线程 {thread_id} 监听表格元素超时（{elapsed_time:.1f}秒），"
            f"页面 {page_num} 未找到表格元素，结束当前进程"
        )
        # 退出当前进程
        import sys

        sys.exit(1)

    # 获取表格行（使用找到表格的页面对象）
    rows_element, rows_count = get_table_rows(current_page_obj)

    # 处理所有行，获取数据列表
    row_data_list = process_table_rows(
        rows_element,
        rows_count,
        clean_text,
        extract_row_data,
    )

    # 将本页的所有行数据写入数据库
    success_count, error_count = _save_page_data(row_data_list, thread_db, thread_id)

    return success_count, error_count


def process_pages_range(
    start_page: int,
    end_page: int,
    thread_id: int,
    database_path: str,
    base_url: str,
    config: Dict,
) -> Dict:
    """处理指定范围的页面

    Args:
        start_page: 起始页面号
        end_page: 结束页面号
        thread_id: 线程ID
        database_path: 数据库文件路径
        base_url: 基础URL
        config: 配置字典

    Returns:
        dict: 处理结果
    """
    # 步骤1: 从配置中读取抓取器配置信息
    scraper_config = config.get("scraper", {})
    # 步骤2: 获取是否启用 WAL 模式的配置（用于提高 SQLite 并发性能）
    use_wal_mode = scraper_config.get("use_wal_mode", True)

    # 步骤3: 在线程中创建独立的数据库连接（整个线程生命周期内复用）
    # 注意：每个线程必须使用独立的数据库连接，这是 SQLite 多线程操作的要求
    thread_db = initialize_database(database_path, use_wal_mode)

    # 步骤4: 记录线程开始处理页面范围的日志
    logger.info(format_page_range_start(thread_id, start_page, end_page))

    try:
        # 步骤5: 初始化统计变量，用于记录处理过程中的成功数、失败数和处理页数
        processed_count = 0
        total_success = 0
        total_error = 0

        # 步骤6: 在线程中创建独立的 Playwright 实例和浏览器（整个线程生命周期内复用）
        # 使用 with 语句确保资源正确释放
        with sync_playwright() as playwright:
            # 步骤7: 根据配置创建浏览器和上下文（包含 viewport、user_agent 等设置）
            browser, context = create_browser_context_from_config(
                playwright, scraper_config
            )
            page = None

            try:
                # 步骤8: 创建浏览器页面对象，用于后续的页面操作
                page = create_browser_page(context)

                # 步骤9: 循环处理指定范围内的每个页面（从 start_page 到 end_page，包含两端）
                current_page = start_page
                while current_page <= end_page:
                    page_num = current_page
                    try:
                        # 步骤10: 记录开始处理当前页面的日志
                        logger.info(
                            format_page_start(thread_id, start_page, end_page, page_num)
                        )
                        # 步骤11: 处理单个页面（加载页面、提取数据、保存到数据库）
                        success_count, error_count = _process_single_page(
                            page, context, page_num, base_url, thread_db, thread_id
                        )

                        # 步骤12: 累计统计信息（累加成功数、失败数，增加处理页数）
                        total_success += success_count
                        total_error += error_count
                        processed_count += 1
                        # 步骤13: 记录当前页面处理完成的日志（包含成功和失败数量）
                        logger.info(
                            format_page_complete(
                                thread_id,
                                start_page,
                                end_page,
                                page_num,
                                success_count,
                                error_count,
                            )
                        )
                        # 页面处理成功，继续下一个页面
                        current_page += 1

                    except (TimeoutError, RuntimeError, ValueError) as e:
                        # 步骤14: 处理页面处理过程中的异常（超时、运行时错误、值错误等）
                        # 记录错误日志，增加错误计数，然后继续处理下一个页面
                        total_error += 1
                        logger.error(
                            format_page_error(
                                thread_id, start_page, end_page, page_num, e
                            )
                        )
                        current_page += 1
                        continue

                    except SystemExit:
                        # 步骤15a: 捕获停止请求（SystemExit），退出循环
                        logger.warning(
                            f"线程 {thread_id} 收到停止请求，退出页面处理循环"
                        )
                        break
                    except Exception as e:
                        # 步骤15: 捕获其他异常（包括浏览器相关的异常）
                        should_retry, (browser, context, page) = handle_browser_error(
                            e,
                            playwright,
                            scraper_config,
                            browser,
                            context,
                            page,
                            thread_id,
                            page_num,
                        )

                        if should_retry:
                            # 浏览器已重新创建，重新处理当前页面
                            continue
                        else:
                            # 非浏览器异常或重新创建失败，记录错误并继续下一个页面
                            total_error += 1
                            logger.error(
                                format_page_error(
                                    thread_id, start_page, end_page, page_num, e
                                )
                            )
                            current_page += 1
                            continue

                # 步骤16: 记录整个页面范围处理完成的日志（包含总页数、总成功数、总失败数）
                logger.info(
                    format_page_range_complete(
                        thread_id,
                        start_page,
                        end_page,
                        processed_count,
                        total_success,
                        total_error,
                    )
                )

                # 步骤17: 构建并返回处理结果字典（包含线程ID、页面范围、统计数据等）
                return build_result(
                    thread_id,
                    start_page=start_page,
                    end_page=end_page,
                    processed_count=processed_count,
                    success_count=total_success,
                    error_count=total_error,
                )

            finally:
                # 步骤18: 清理浏览器资源（关闭上下文和浏览器，释放系统资源）
                try:
                    if page:
                        page.close()
                except Exception:
                    pass
                try:
                    if context:
                        context.close()
                except Exception:
                    pass
                try:
                    if browser:
                        browser.close()
                except Exception:
                    pass

    finally:
        # 步骤19: 关闭数据库连接（在整个线程处理完成后统一关闭，确保资源释放）
        try:
            thread_db.close()
        except Exception:
            pass
