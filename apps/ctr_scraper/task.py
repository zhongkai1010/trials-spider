"""CHICTR 数据抓取浏览器管理模块

提供浏览器生命周期管理、任务协调、错误处理等功能。
"""

import os
import sys
from typing import Dict, Optional, Any

# TODO #1: sys.path重复插入 - 统一在入口文件处理，或使用相对导入
# 将项目根目录加入 sys.path，便于导入 common 包
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from playwright.sync_api import sync_playwright  # type: ignore

import logging

from common.browser import (  # type: ignore
    create_browser_context_from_config,
    create_browser_page,
    cleanup_browser_resources,
    is_browser_connection_error,
)

from utils.database import create_database_connection
from utils.page import process_single_page
from utils.log import (
    format_page_range_start,
    format_page_start,
    format_page_complete,
    format_page_error,
    format_page_range_complete,
    format_database_close_error,
    format_browser_connection_error_exit,
    format_browser_resources_cleared,
    format_result_built,
    format_cleanup_browser_resources_error,
)
from utils.constants import (
    RESULT_KEY_THREAD_ID,
    RESULT_KEY_TOTAL_PROCESSED,
    RESULT_KEY_SUCCESS_COUNT,
    RESULT_KEY_ERROR_COUNT,
    RESULT_KEY_STATUS,
    RESULT_KEY_START_PAGE,
    RESULT_KEY_END_PAGE,
    RESULT_STATUS_COMPLETED,
)


def build_result(
    thread_id: int,
    start_page: int | None = None,
    end_page: int | None = None,
    processed_count: int = 0,
    success_count: int = 0,
    error_count: int = 0,
) -> Dict:
    """构建处理结果字典

    Args:
        thread_id: 线程ID
        start_page: 起始页面（页面范围时使用）
        end_page: 结束页面（页面范围时使用）
        processed_count: 处理数量
        success_count: 成功数
        error_count: 失败数

    Returns:
        dict: 处理结果
    """
    result = {
        RESULT_KEY_THREAD_ID: thread_id,
        RESULT_KEY_TOTAL_PROCESSED: processed_count,
        RESULT_KEY_SUCCESS_COUNT: success_count,
        RESULT_KEY_ERROR_COUNT: error_count,
        RESULT_KEY_STATUS: RESULT_STATUS_COMPLETED,
    }

    if start_page is not None and end_page is not None:
        result[RESULT_KEY_START_PAGE] = start_page
        result[RESULT_KEY_END_PAGE] = end_page

    return result


# TODO #3: 函数参数过多 - 封装为配置对象或使用**kwargs配合类型检查
def process_pages_range(
    start_page: int,
    end_page: int,
    thread_id: int,
    database_path: str,
    base_url: str,
    scraper_config: Dict,  # TODO #2: 配置字典传递过多 - 使用dataclass或TypedDict定义配置结构
    pages_pbar: Optional[Any],
    logger: logging.Logger,
) -> Dict:
    """处理指定范围的页面

    Args:
        start_page: 起始页面号
        end_page: 结束页面号
        thread_id: 线程ID
        database_path: 数据库文件路径
        base_url: 基础URL
        scraper_config: 抓取任务配置字典
        pages_pbar: 页面进度条对象（可选），用于更新页面处理进度
        logger: 日志对象

    Returns:
        dict: 处理结果
    """

    # 步骤1: 获取是否启用 WAL 模式的配置（用于提高 SQLite 并发性能）
    use_wal_mode = scraper_config.get("use_wal_mode", True)
    # 步骤1.1: 获取是否启用批量操作的配置
    use_batch = scraper_config.get("db_batch_enabled", True)
    # 步骤1.2: 获取页面加载延迟时间（从配置中读取）
    page_load_delay = scraper_config.get("sleep_page_load_delay", 1.0)

    # TODO #16: 数据库连接未使用上下文管理器 - 使用上下文管理器确保资源释放
    # 步骤3: 在线程中创建独立的数据库连接（整个线程生命周期内复用）
    thread_db = create_database_connection(database_path, use_wal_mode)  # TODO #5: 数据库连接复用不足 - 考虑连接池或优化批量操作大小

    # 步骤4: 记录线程开始处理页面范围的日志
    logger.info(format_page_range_start(thread_id, start_page, end_page))

    try:
        # 步骤5: 初始化统计变量，用于记录处理过程中的成功数、失败数和处理页数
        processed_count = 0
        total_success = 0
        total_error = 0

        # TODO #17: Playwright实例生命周期管理 - 考虑共享Playwright实例（需注意线程安全）
        # 步骤6: 在线程中创建独立的 Playwright 实例和浏览器（整个线程生命周期内复用）
        with sync_playwright() as playwright:
            # 步骤7: 根据配置创建浏览器和上下文（包含 viewport、user_agent 等设置）
            browser, context = create_browser_context_from_config(
                playwright, scraper_config
            )
            page = None

            try:
                # 步骤8: 创建浏览器页面对象，用于后续的页面操作
                page = create_browser_page(context)

                # TODO #33: 断点续传功能 - 支持断点续传，记录已处理页面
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
                        success_count, error_count = process_single_page(
                            page,
                            page_num,
                            base_url,
                            thread_db,
                            thread_id,
                            page_load_delay=page_load_delay,
                            use_batch=use_batch,
                            timeout_config=scraper_config,
                            pages_pbar=pages_pbar,
                        )
                        # 步骤12: 累计统计信息（累加成功数、失败数，增加处理页数）
                        total_success += success_count
                        total_error += error_count
                        processed_count += 1
                        # 更新页面进度条（每完成一个页面就+1）
                        if pages_pbar:
                            pages_pbar.update(1)
                            pages_pbar.set_postfix(成功=total_success, 失败=total_error)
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

                    except Exception as e:  # TODO #10: 异常捕获过于宽泛 - 细化异常类型，区分可恢复与不可恢复错误
                        # 捕获所有异常，记录日志
                        total_error += 1
                        processed_count += 1  # 即使失败，也算处理了一页
                        logger.error(
                            format_page_error(
                                thread_id, start_page, end_page, page_num, e
                            )
                        )

                        # 更新页面进度条（即使失败，也算处理了一页）
                        if pages_pbar:
                            pages_pbar.update(1)
                            pages_pbar.set_postfix(成功=total_success, 失败=total_error)

                        # TODO #11: 浏览器错误恢复机制不完善 - 添加重试机制，支持自动恢复
                        # 检测是否是浏览器连接错误，如果是则立即退出
                        if is_browser_connection_error(e):
                            logger.warning(
                                format_browser_connection_error_exit(
                                    thread_id, start_page, end_page, processed_count
                                )
                            )
                            # 将资源设为 None，避免 finally 块中的清理操作阻塞
                            page = None
                            context = None
                            browser = None
                            logger.info(format_browser_resources_cleared(thread_id))
                            result = build_result(
                                thread_id,
                                start_page=start_page,
                                end_page=end_page,
                                processed_count=processed_count,
                                success_count=total_success,
                                error_count=total_error,
                            )
                            logger.info(format_result_built(thread_id))
                            return result

                        # 其他异常，跳过当前页面继续处理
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
                # TODO #15: 浏览器资源清理顺序 - 使用上下文管理器确保资源释放
                # 步骤18: 清理浏览器资源（关闭页面、上下文和浏览器，释放系统资源）
                try:
                    cleanup_browser_resources(browser, context, page, thread_id, logger)
                except Exception as cleanup_error:  # TODO #10: 异常捕获过于宽泛
                    # 清理过程中的异常不应该阻止函数返回
                    logger.warning(
                        format_cleanup_browser_resources_error(thread_id, cleanup_error)
                    )

    finally:
        # TODO #16: 数据库连接未使用上下文管理器 - 使用上下文管理器确保资源释放
        # 步骤19: 关闭数据库连接（在整个线程处理完成后统一关闭，确保资源释放）
        try:
            if thread_db:
                thread_db.close()
        except Exception as e:  # TODO #10: 异常捕获过于宽泛
            logger.warning(format_database_close_error(thread_id, e))
