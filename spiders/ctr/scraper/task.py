"""CHICTR 数据抓取任务处理模块

提供线程级别的页面处理逻辑，包括数据库写入、页面抓取等功能。
"""

import os
import sys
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

from spiders.ctr.store import insert_chictr_trials_if_not_exists, initialize_database
from spiders.ctr.scraper.utils import (
    extract_row_data,
    get_table_rows,
    load_page,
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
            inserted = insert_chictr_trials_if_not_exists(thread_db, row_data)
            if inserted:
                success_count += 1
                logger.info(format_data_insert_success(thread_id, registration_number))
            else:
                logger.info(format_data_exists(thread_id, registration_number))
        except Exception as e:
            error_count += 1
            logger.error(format_data_insert_error(thread_id, registration_number, e))

    return success_count, error_count


def _process_single_page(
    page,
    page_num: int,
    base_url: str,
    thread_db: SQLiteClient,
    thread_id: int,
) -> tuple[int, int]:
    """处理单个页面

    Args:
        page: Playwright 页面对象
        page_num: 页码
        base_url: 基础URL
        thread_db: 数据库连接
        thread_id: 线程ID

    Returns:
        tuple: (成功数量, 失败数量)
    """
    # 加载指定页面
    load_page(page, page_num, base_url)

    # 获取表格行
    rows_element, rows_count = get_table_rows(page)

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

            try:
                # 步骤8: 创建浏览器页面对象，用于后续的页面操作
                page = create_browser_page(context)

                # 步骤9: 循环处理指定范围内的每个页面（从 start_page 到 end_page，包含两端）
                for page_num in range(start_page, end_page + 1):
                    try:
                        # 步骤10: 记录开始处理当前页面的日志
                        logger.info(
                            format_page_start(thread_id, start_page, end_page, page_num)
                        )
                        # 步骤11: 处理单个页面（加载页面、提取数据、保存到数据库）
                        success_count, error_count = _process_single_page(
                            page, page_num, base_url, thread_db, thread_id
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

                    except (TimeoutError, RuntimeError, ValueError) as e:
                        # 步骤14: 处理页面处理过程中的异常（超时、运行时错误、值错误等）
                        # 记录错误日志，增加错误计数，然后继续处理下一个页面
                        total_error += 1
                        logger.error(
                            format_page_error(
                                thread_id, start_page, end_page, page_num, e
                            )
                        )
                        continue

                # 步骤15: 记录整个页面范围处理完成的日志（包含总页数、总成功数、总失败数）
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

                # 步骤16: 构建并返回处理结果字典（包含线程ID、页面范围、统计数据等）
                return build_result(
                    thread_id,
                    start_page=start_page,
                    end_page=end_page,
                    processed_count=processed_count,
                    success_count=total_success,
                    error_count=total_error,
                )

            finally:
                # 步骤17: 清理浏览器资源（关闭上下文和浏览器，释放系统资源）
                try:
                    context.close()
                    browser.close()
                except Exception:
                    pass

    finally:
        # 步骤18: 关闭数据库连接（在整个线程处理完成后统一关闭，确保资源释放）
        try:
            thread_db.close()
        except Exception:
            pass
