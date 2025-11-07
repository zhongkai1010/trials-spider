"""CHICTR 数据抓取浏览器管理模块

提供浏览器生命周期管理、任务协调、错误处理等功能。
"""

import os
import sys
from typing import Dict, TYPE_CHECKING

from playwright.sync_api import sync_playwright

if TYPE_CHECKING:
    from playwright.sync_api import Playwright

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from store import initialize_database
from spiders.ctr.scraper.utils import build_result
from spiders.ctr.scraper.log import (
    format_page_range_start,
    format_page_start,
    format_page_complete,
    format_page_error,
    format_page_range_complete,
    format_stop_request,
    format_database_close_error,
)
from common.browser import (
    create_browser_context_from_config,
    create_browser_page,
    handle_browser_error,
    cleanup_browser_resources,
)
from spiders.ctr.scraper.sleep import SleepManager
from spiders.ctr.scraper.retry import (
    RetryConfig,
    retry_with_backoff,
    is_retryable_error,
)
from spiders.ctr.scraper.page import process_single_page

logger = logging.getLogger(__name__)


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
    # 步骤2.1: 获取是否启用批量操作的配置（优化点 #3, #26）
    use_batch = scraper_config.get("db_batch_enabled", True)

    # 步骤2.5: 创建休眠管理器（从配置中读取休眠时间参数）
    sleep_manager = SleepManager.from_config(scraper_config)

    # 步骤2.6: 创建重试配置（从配置中读取重试参数，优化点 #13）
    retry_config = RetryConfig.from_config(scraper_config)

    # 步骤2.7: 获取浏览器重启重试配置（优化点 #5）
    browser_recreate_retry_config = {
        "browser_recreate_max_retries": scraper_config.get(
            "browser_recreate_max_retries", 3
        ),
        "browser_recreate_retry_interval": scraper_config.get(
            "browser_recreate_retry_interval", 2.0
        ),
        "browser_recreate_retry_backoff_factor": scraper_config.get(
            "browser_recreate_retry_backoff_factor", 1.5
        ),
        "browser_recreate_retry_max_interval": scraper_config.get(
            "browser_recreate_retry_max_interval", 15.0
        ),
    }

    # 步骤3: 在线程中创建独立的数据库连接（整个线程生命周期内复用）
    # 注意：每个线程必须使用独立的数据库连接，这是 SQLite 多线程操作的要求
    # 优化点 #3 - 数据库连接管理优化（已实现）：
    # 1. 使用统一的 initialize_database 函数，确保配置一致（WAL模式、busy_timeout等）
    # 2. 已实现批量写入操作（batch_insert_or_update_ctr_trials），使用事务批量提交
    # 3. 连接在整个线程生命周期内复用，减少连接创建开销
    # 注意：SQLite 多线程要求每个线程使用独立连接，这是 SQLite 的设计限制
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
        # 优化点 #25 - 浏览器资源复用（已实现线程内复用）
        # 设计选择：每个线程保持独立的Browser，支持手动操作（如关闭某个线程的浏览器）
        # 当前实现：
        #   - 每个线程创建独立的Browser实例（支持手动操作和独立控制）
        #   - Browser在整个线程生命周期内复用（处理多个页面，避免重复创建）
        #   - 如果Browser崩溃或被手动关闭，会自动重新创建（handle_browser_error）
        # 可优化点：
        #   - 添加Browser健康检查机制，定期检查Browser是否正常
        #   - 优化Browser重建逻辑，减少重建开销
        #   - 添加Browser资源使用统计（内存、CPU等）
        #   - 考虑延迟创建Browser（仅在需要时创建）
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
                        success_count, error_count = process_single_page(
                            page,
                            context,
                            page_num,
                            base_url,
                            thread_db,
                            thread_id,
                            sleep_manager,
                            use_batch=use_batch,
                            timeout_config=scraper_config,
                        )

                        # 步骤12: 累计统计信息（累加成功数、失败数，增加处理页数）
                        total_success += success_count
                        total_error += error_count
                        processed_count += 1
                        # 页面处理成功，重置退避计数器
                        sleep_manager.reset_backoff()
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
                        # 优化点 #7 - 进程退出方式优化：异常被捕获并记录，继续处理下一个页面
                        # 优化点 #13 - 缺少重试机制：使用重试机制自动重试失败的操作

                        # 判断是否可重试
                        is_retryable, reason = is_retryable_error(e, retry_config)

                        if is_retryable and retry_config.max_retries > 0:
                            # 可重试，使用重试机制
                            logger.warning(
                                f"线程 {thread_id} 页面 {page_num} 处理失败（{reason}），"
                                f"将重试最多 {retry_config.max_retries} 次"
                            )

                            # 定义重试函数（使用闭包捕获变量）
                            def retry_process_page():
                                # 确保 page 不为 None
                                if page is None:
                                    raise RuntimeError("页面对象为 None，无法重试")
                                return process_single_page(
                                    page,
                                    context,
                                    page_num,
                                    base_url,
                                    thread_db,
                                    thread_id,
                                    sleep_manager,
                                    use_batch=use_batch,
                                    timeout_config=scraper_config,
                                )

                            # 执行重试
                            success, result, retry_history = retry_with_backoff(
                                retry_process_page,
                                retry_config,
                                logger=logger,
                                context=f"处理页面 {page_num}",
                                thread_id=thread_id,
                            )

                            if success:
                                # 重试成功
                                success_count, error_count = result
                                total_success += success_count
                                total_error += error_count
                                processed_count += 1
                                sleep_manager.reset_backoff()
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
                                current_page += 1
                                continue
                            else:
                                # 重试失败，记录重试历史
                                last_error = result
                                retry_count = len(
                                    [
                                        h
                                        for h in retry_history
                                        if h.get("status") == "failed"
                                    ]
                                )
                                logger.error(
                                    f"线程 {thread_id} 页面 {page_num} 处理失败，"
                                    f"已重试 {retry_count} 次：{type(last_error).__name__} - {str(last_error)}"
                                )
                                total_error += 1
                                current_page += 1
                                continue
                        else:
                            # 不可重试或未启用重试，直接跳过
                            total_error += 1
                            logger.error(
                                format_page_error(
                                    thread_id, start_page, end_page, page_num, e
                                )
                            )
                            logger.warning(
                                f"线程 {thread_id} 页面 {page_num} 处理失败，已跳过。"
                                f"失败原因：{type(e).__name__} - {str(e)}（{reason}）"
                            )
                            current_page += 1
                            continue

                    except SystemExit:
                        # 步骤15a: 捕获停止请求（SystemExit），退出循环
                        logger.warning(format_stop_request(thread_id))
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
                            retry_config=browser_recreate_retry_config,  # 优化点 #5
                        )

                        if should_retry:
                            # 浏览器已重新创建，重新处理当前页面（这本身就是一种重试）
                            continue
                        else:
                            # 非浏览器异常或重新创建失败，尝试使用重试机制（优化点 #13）
                            is_retryable, reason = is_retryable_error(e, retry_config)

                            if is_retryable and retry_config.max_retries > 0:
                                # 可重试，使用重试机制
                                logger.warning(
                                    f"线程 {thread_id} 页面 {page_num} 处理失败（{reason}），"
                                    f"将重试最多 {retry_config.max_retries} 次"
                                )

                                # 定义重试函数（使用闭包捕获变量）
                                def retry_process_page():
                                    # 确保 page 不为 None
                                    if page is None:
                                        raise RuntimeError("页面对象为 None，无法重试")
                                    return process_single_page(
                                        page,
                                        context,
                                        page_num,
                                        base_url,
                                        thread_db,
                                        thread_id,
                                        sleep_manager,
                                        use_batch=use_batch,
                                        timeout_config=scraper_config,
                                    )

                                # 执行重试
                                success, result, retry_history = retry_with_backoff(
                                    retry_process_page,
                                    retry_config,
                                    logger=logger,
                                    context=f"处理页面 {page_num}",
                                    thread_id=thread_id,
                                )

                                if success:
                                    # 重试成功
                                    success_count, error_count = result
                                    total_success += success_count
                                    total_error += error_count
                                    processed_count += 1
                                    sleep_manager.reset_backoff()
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
                                    current_page += 1
                                    continue
                                else:
                                    # 重试失败
                                    last_error = result
                                    retry_count = len(
                                        [
                                            h
                                            for h in retry_history
                                            if h.get("status") == "failed"
                                        ]
                                    )
                                    logger.error(
                                        f"线程 {thread_id} 页面 {page_num} 处理失败，"
                                        f"已重试 {retry_count} 次：{type(last_error).__name__} - {str(last_error)}"
                                    )
                                    total_error += 1
                                    current_page += 1
                                    continue
                            else:
                                # 不可重试或未启用重试，直接跳过
                                total_error += 1
                                logger.error(
                                    format_page_error(
                                        thread_id, start_page, end_page, page_num, e
                                    )
                                )
                                logger.warning(
                                    f"线程 {thread_id} 页面 {page_num} 处理失败，已跳过。"
                                    f"失败原因：{type(e).__name__} - {str(e)}（{reason}）"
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
                # 步骤18: 清理浏览器资源（关闭页面、上下文和浏览器，释放系统资源）
                # 优化点 #20 - 资源清理不完整：使用统一的资源清理函数，确保所有资源都被正确清理
                cleanup_browser_resources(browser, context, page, thread_id, logger)

    finally:
        # 步骤19: 关闭数据库连接（在整个线程处理完成后统一关闭，确保资源释放）
        # 优化点 #3：确保连接正确关闭，避免资源泄漏
        # 优化点 #10 - 日志格式统一：使用格式化函数
        try:
            if thread_db:
                thread_db.close()
        except Exception as e:
            logger.warning(format_database_close_error(thread_id, e))
