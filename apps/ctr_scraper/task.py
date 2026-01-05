"""CHICTR 数据抓取浏览器管理模块

提供浏览器生命周期管理、任务协调、错误处理等功能。
"""

import contextlib
import logging
import os
import sys
from typing import Any, Dict, Optional, cast

from playwright.sync_api import sync_playwright

# 将项目根目录加入 sys.path，便于导入 common 包
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# ruff: noqa: E402

from common.browser import (
    create_browser_context_from_config,
    create_browser_page,
    is_browser_connection_error,
)
from common.sqlite import DatabaseConfig, SQLiteClient

from utils.browser import browser_resource_manager
from utils.config import ScraperConfig
from utils.page import process_single_page
from utils.log import (
    format_page_range_start,
    format_page_start,
    format_page_complete,
    format_page_error,
    format_page_range_complete,
    format_browser_connection_error_exit,
    format_browser_resources_cleared,
    format_result_built,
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


def process_pages_range(
    start_page: int,
    end_page: int,
    thread_id: int,
    database_path: str,
    base_url: str,
    scraper_config: ScraperConfig,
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

    # 步骤2: 记录线程开始处理页面范围的日志
    logger.info(format_page_range_start(thread_id, start_page, end_page))

    # 步骤3: 在线程中创建独立的数据库连接（整个线程生命周期内复用）
    # 使用上下文管理器确保资源释放
    config = DatabaseConfig(
        use_wal_mode=use_wal_mode,
        create_if_not_exists=True,
    )
    with contextlib.closing(SQLiteClient(database_path, config)) as thread_db:
        # 步骤4: 初始化统计变量，用于记录处理过程中的成功数、失败数和处理页数
        processed_count = 0
        total_success = 0
        total_error = 0

        # 步骤5: 在线程中创建独立的 Playwright 实例和浏览器（整个线程生命周期内复用）
        with sync_playwright() as playwright:
            # 步骤6: 根据配置创建浏览器和上下文（包含 viewport、user_agent 等设置）
            # 类型转换：ScraperConfig TypedDict 在运行时就是 Dict，与函数签名兼容
            browser, context = create_browser_context_from_config(
                playwright, cast(Dict[str, Any], scraper_config)
            )
            page = None

            # 步骤7: 使用上下文管理器管理浏览器资源，确保资源正确释放
            with browser_resource_manager(
                browser, context, page, thread_id, logger
            ) as (
                managed_browser,
                managed_context,
                managed_page,
            ):
                # 步骤8: 创建浏览器页面对象，用于后续的页面操作
                # 类型断言：确保 managed_context 不是 None（从 create_browser_context_from_config 创建，应该不为 None）
                if managed_context is None:
                    raise RuntimeError("浏览器上下文创建失败，managed_context 为 None")
                page = create_browser_page(managed_context)

                # 步骤9: 循环处理指定范围内的每个页面（从 start_page 到 end_page，包含两端）
                current_page = start_page

                while current_page <= end_page:
                    page_num = current_page
                    try:
                        # 步骤8.1: 记录开始处理当前页面的日志
                        logger.info(
                            format_page_start(thread_id, start_page, end_page, page_num)
                        )
                        # 步骤8.2: 处理单个页面（加载页面、提取数据、保存到数据库）
                        success_count, error_count = process_single_page(
                            page,
                            page_num,
                            base_url,
                            thread_db,
                            thread_id,
                            page_load_delay=page_load_delay,
                            use_batch=use_batch,
                            timeout_config=cast(Dict[str, Any], scraper_config),
                            pages_pbar=pages_pbar,
                        )
                        # 步骤8.3: 累计统计信息（累加成功数、失败数，增加处理页数）
                        total_success += success_count
                        total_error += error_count
                        processed_count += 1
                        # 更新页面进度条（每完成一个页面就+1）
                        if pages_pbar:
                            pages_pbar.update(1)
                            pages_pbar.set_postfix(成功=total_success, 失败=total_error)
                        # 步骤8.4: 记录当前页面处理完成的日志（包含成功和失败数量）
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

                    except (RuntimeError, ConnectionError, TimeoutError) as e:
                        # 明确的异常类型：运行时错误、连接错误、超时错误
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

                        # 检测是否是浏览器连接错误，如果是则立即退出
                        if is_browser_connection_error(e):
                            logger.warning(
                                format_browser_connection_error_exit(
                                    thread_id, start_page, end_page, processed_count
                                )
                            )
                            # 将资源设为 None，避免上下文管理器中的清理操作阻塞
                            page = None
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
                    except Exception as e:
                        # 其他未知异常
                        total_error += 1
                        processed_count += 1  # 即使失败，也算处理了一页
                        logger.error(
                            format_page_error(
                                thread_id, start_page, end_page, page_num, e
                            ),
                            exc_info=True,
                        )

                        # 更新页面进度条（即使失败，也算处理了一页）
                        if pages_pbar:
                            pages_pbar.update(1)
                            pages_pbar.set_postfix(成功=total_success, 失败=total_error)

                        # 检测是否是浏览器连接错误，如果是则立即退出
                        if is_browser_connection_error(e):
                            logger.warning(
                                format_browser_connection_error_exit(
                                    thread_id, start_page, end_page, processed_count
                                )
                            )
                            # 将资源设为 None，避免上下文管理器中的清理操作阻塞
                            page = None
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

                # 步骤10: 记录整个页面范围处理完成的日志（包含总页数、总成功数、总失败数）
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

                # 步骤11: 构建并返回处理结果字典（包含线程ID、页面范围、统计数据等）
                return build_result(
                    thread_id,
                    start_page=start_page,
                    end_page=end_page,
                    processed_count=processed_count,
                    success_count=total_success,
                    error_count=total_error,
                )
