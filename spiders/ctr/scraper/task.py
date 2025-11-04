"""CHICTR 数据抓取任务处理模块

提供线程级别的页面处理逻辑，包括数据库写入、页面抓取等功能。
"""

import os
import sys
from typing import Callable, Dict, List

from playwright.sync_api import sync_playwright

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.browser import (
    create_browser,
    create_browser_context,
    create_browser_page,
    clean_text,
)
from common.log import setup_logger_from_config
from common.sqlite import SQLiteClient

from spiders.ctr.scraper.store import insert_chictr_trials_data_if_not_exists
from spiders.ctr.scraper.utils import (
    extract_row_data,
    format_output,
    get_table_rows,
    load_page,
)

# 创建 logger（将在 process_pages_range 函数中根据配置初始化）
logger = logging.getLogger(__name__)


def process_table_rows(
    rows_element,
    rows_count: int,
    clean_text_func: Callable[[str], str],
    extract_row_data_func: Callable,
    format_output_func: Callable[[dict], str],
) -> List[dict]:
    """
    处理表格所有行

    Args:
        rows_element: 行元素定位器
        rows_count: 总行数
        clean_text_func: 文本清理函数
        extract_row_data_func: 数据提取函数
        format_output_func: 格式化输出函数（用于日志记录）

    Returns:
        List[dict]: 所有行的数据字典列表
    """
    output_data = []
    # 从第2行开始处理（跳过表头）
    for row_num in range(2, rows_count + 1):
        try:
            row_element = rows_element.nth(row_num - 1)

            # 等待行元素可见
            row_element.wait_for(state="visible", timeout=5000)

            # 获取该行的所有文本内容
            cells = row_element.locator("td").all()

            # 提取行数据
            row_data = extract_row_data_func(cells, clean_text_func)

            # 添加到输出列表
            output_data.append(row_data)

        except (TimeoutError, AttributeError, ValueError, RuntimeError):
            # 错误处理由调用方决定是否记录
            continue

    return output_data


def process_pages_range(
    start_page: int,
    end_page: int,
    thread_id: int,
    database_path: str,
    base_url: str,
    config: Dict,
) -> Dict:
    """
    处理指定范围的页面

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
    # 根据配置初始化 logger
    from pathlib import Path

    ctr_dir = Path(__file__).parent.parent
    default_log_dir = ctr_dir / "logs"
    setup_logger_from_config(
        config=config,
        logger_name=__name__,
        default_log_filename="task.log",
        default_log_dir=default_log_dir,
    )

    logger.info(f"线程 {thread_id} 开始处理：第 {start_page} 页到第 {end_page} 页")

    # 从配置中读取浏览器配置
    scraper_config = config.get("scraper", {})
    use_wal_mode = scraper_config.get("use_wal_mode", True)

    # 在线程中创建独立的数据库连接
    logger.info(f"线程 {thread_id} 初始化数据库连接...")
    thread_db = SQLiteClient(database_path)
    thread_db.conn.execute("PRAGMA busy_timeout = 30000")
    logger.info(f"线程 {thread_id} 数据库连接已建立，busy_timeout = 30000")

    # 如果配置了 WAL 模式，启用它
    if use_wal_mode:
        thread_db.execute_and_commit("PRAGMA journal_mode=WAL")
        logger.info(f"线程 {thread_id} 已启用 WAL 模式")

    # 在线程中创建独立的 playwright 实例
    logger.info(f"线程 {thread_id} 初始化 Playwright 浏览器...")
    with sync_playwright() as playwright:
        # 创建浏览器
        browser = create_browser(
            playwright,
            headless=scraper_config.get("headless", True),
            slow_mo=scraper_config.get("slow_mo", 500),
        )
        logger.info(f"线程 {thread_id} 浏览器已创建")

        # 创建浏览器上下文
        user_agent = scraper_config.get("user_agent")
        context = create_browser_context(
            browser,
            viewport_width=scraper_config.get("viewport_width", 1920),
            viewport_height=scraper_config.get("viewport_height", 1080),
            user_agent=user_agent if user_agent else None,
            locale=scraper_config.get("locale", "zh-CN"),
            timezone_id=scraper_config.get("timezone", "Asia/Shanghai"),
            permissions=scraper_config.get("permissions", ["geolocation"]),
        )
        logger.info(f"线程 {thread_id} 浏览器上下文已创建")

        try:
            # 创建页面
            page = create_browser_page(context)
            logger.info(f"线程 {thread_id} 页面已创建，开始处理页面")

            total_pages = end_page - start_page + 1
            processed_count = 0
            success_count = 0
            error_count = 0

            # 循环处理页面
            for page_num in range(start_page, end_page + 1):
                try:
                    # 加载指定页面
                    logger.info(f"线程 {thread_id} 开始加载第 {page_num} 页...")
                    load_page(page, page_num, base_url)
                    logger.info(f"线程 {thread_id} 第 {page_num} 页加载完成")

                    # 获取表格行
                    logger.info(f"线程 {thread_id} 开始提取第 {page_num} 页表格数据...")
                    rows_element, rows_count = get_table_rows(page)
                    logger.info(
                        f"线程 {thread_id} 第 {page_num} 页共 {rows_count} 行数据"
                    )

                    # 处理所有行，获取数据列表
                    row_data_list = process_table_rows(
                        rows_element,
                        rows_count,
                        clean_text,
                        extract_row_data,
                        format_output,
                    )
                    logger.info(
                        f"线程 {thread_id} 第 {page_num} 页数据提取完成，共 {len(row_data_list)} 条记录"
                    )

                    # 将本页的所有行数据写入数据库
                    page_inserted_count = 0
                    page_skipped_count = 0
                    for row_data in row_data_list:
                        registration_number = row_data.get("registration_number", "")
                        research_title = row_data.get("research_title", "")
                        registration_time = row_data.get("registration_time", "")

                        try:
                            # 根据 registration_number 判断是否存在，存在则跳过，不存在则新增
                            inserted = insert_chictr_trials_data_if_not_exists(
                                thread_db, row_data
                            )
                            if inserted:
                                success_count += 1
                                page_inserted_count += 1
                                # 记录插入成功的日志
                                logger.info(
                                    f"线程 {thread_id} 新增数据成功：注册号={registration_number}, "
                                    f"注册题目={research_title}, 注册时间={registration_time}"
                                )
                            else:
                                page_skipped_count += 1
                                # 记录跳过（已存在）的日志
                                logger.info(
                                    f"线程 {thread_id} 跳过数据（已存在）：注册号={registration_number}, "
                                    f"注册题目={research_title}, 注册时间={registration_time}"
                                )
                        except Exception as e:
                            error_count += 1
                            # 记录插入失败的日志
                            logger.error(
                                f"线程 {thread_id} 新增数据失败：注册号={registration_number}, "
                                f"注册题目={research_title}, 注册时间={registration_time}, 错误={e}"
                            )
                            continue

                    logger.info(
                        f"线程 {thread_id} 第 {page_num} 页处理完成：新增 {page_inserted_count} 条，跳过 {page_skipped_count} 条"
                    )
                    processed_count += 1

                except (TimeoutError, RuntimeError, ValueError) as e:
                    error_count += 1
                    logger.error(f"线程 {thread_id} 处理第 {page_num} 页时出错: {e}")
                    continue

            result = {
                "thread_id": thread_id,
                "start_page": start_page,
                "end_page": end_page,
                "total_processed": processed_count,
                "success_count": success_count,
                "error_count": error_count,
                "status": "completed",
            }

            logger.info(
                f"线程 {thread_id} 任务完成：处理了 {processed_count}/{total_pages} 页，"
                f"新增 {success_count} 条数据，错误 {error_count} 次"
            )

            # 关闭数据库连接
            logger.info(f"线程 {thread_id} 关闭数据库连接...")
            try:
                thread_db.close()
                logger.info(f"线程 {thread_id} 数据库连接已关闭")
            except Exception:  # pylint: disable=broad-except
                logger.error(f"线程 {thread_id} 关闭数据库连接时出错")
                pass

            return result

        finally:
            # 清理资源
            logger.info(f"线程 {thread_id} 清理浏览器资源...")
            try:
                context.close()
                browser.close()
                logger.info(f"线程 {thread_id} 浏览器资源已清理")
            except Exception:  # pylint: disable=broad-except
                # 资源清理时不应中断程序，需要捕获所有异常
                logger.error(f"线程 {thread_id} 清理浏览器资源时出错")
                pass
