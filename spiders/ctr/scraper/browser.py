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
    check_context_valid,
    check_page_valid,
    recreate_browser_resources,
)
from spiders.ctr.scraper.sleep import SleepManager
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
    # 步骤2.1: 获取是否启用批量操作的配置
    use_batch = scraper_config.get("db_batch_enabled", True)

    # 步骤2.5: 创建休眠管理器（从配置中读取休眠时间参数）
    sleep_manager = SleepManager.from_config(scraper_config)

    # 步骤3: 在线程中创建独立的数据库连接（整个线程生命周期内复用）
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
                        # 步骤9.5: 在处理页面之前，检查浏览器资源是否有效
                        # 如果资源无效（例如重新创建失败后），尝试重新创建
                        if not check_context_valid(context) or not check_page_valid(page, context):
                            logger.warning(
                                f"线程 {thread_id} 检测到浏览器资源无效，尝试重新创建..."
                            )
                            try:
                                browser, context, page = recreate_browser_resources(
                                    playwright, scraper_config, browser, context, page, thread_id
                                )
                                logger.info(f"线程 {thread_id} 浏览器资源重新创建成功")
                            except Exception as recreate_error:
                                logger.error(
                                    f"线程 {thread_id} 重新创建浏览器资源失败：{recreate_error}，"
                                    f"无法继续处理页面，退出循环"
                                )
                                break
                        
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
                        total_error += 1
                        logger.error(
                            format_page_error(
                                thread_id, start_page, end_page, page_num, e
                            )
                        )
                        logger.warning(
                            f"线程 {thread_id} 页面 {page_num} 处理失败，已跳过。"
                            f"失败原因：{type(e).__name__} - {str(e)}"
                        )
                        current_page += 1
                        continue

                    except SystemExit:
                        # 步骤15a: 捕获停止请求（SystemExit），退出循环
                        logger.warning(format_stop_request(thread_id))
                        break
                    except KeyboardInterrupt:
                        # 步骤15b: 捕获用户中断（KeyboardInterrupt），退出循环
                        logger.warning(f"线程 {thread_id} 收到用户中断信号（Ctrl+C），退出页面处理循环")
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
                            # 非浏览器异常或重新创建失败，直接跳过
                            total_error += 1
                            logger.error(
                                format_page_error(
                                    thread_id, start_page, end_page, page_num, e
                                )
                            )
                            logger.warning(
                                f"线程 {thread_id} 页面 {page_num} 处理失败，已跳过。"
                                f"失败原因：{type(e).__name__} - {str(e)}"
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
                cleanup_browser_resources(browser, context, page, thread_id, logger)

    finally:
        # 步骤19: 关闭数据库连接（在整个线程处理完成后统一关闭，确保资源释放）
        try:
            if thread_db:
                thread_db.close()
        except Exception as e:
            logger.warning(format_database_close_error(thread_id, e))
