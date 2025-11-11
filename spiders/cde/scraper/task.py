"""CDE 数据抓取任务处理模块

提供线程级别的页面处理逻辑，包括页面抓取、文件保存等功能。
"""

import os
import sys
from typing import Dict, Optional, Any

from playwright.sync_api import sync_playwright  # type: ignore

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

import logging

from common.browser import (
    create_browser,
    create_browser_context,
    create_browser_page,
    cleanup_browser_resources,
    is_browser_connection_error,
)

from spiders.cde.scraper.core.log import (
    format_thread_complete,
    format_thread_start,
    format_browser_connection_error_exit,
    format_browser_resources_cleared,
    format_result_built,
    format_cleanup_browser_resources_error,
)
from spiders.cde.scraper.core.utils import (
    go_to_next_trial,
    navigate_to_detail_page,
    incr_stats,
    update_pbar_postfix,
)
from spiders.cde.scraper.page import process_single_page

logger = logging.getLogger(__name__)




def process_pages_range(
    start_page: int,
    end_page: int,
    thread_id: int,
    config: Dict,
    pages_pbar: Optional[Any] = None,
    stats: Optional[Dict] = None,
    pbar_lock: Optional[Any] = None,
) -> dict:
    """处理指定范围的页面

    Args:
        start_page: 起始页面号
        end_page: 结束页面号
        thread_id: 线程ID
        config: 配置信息字典
        pages_pbar: 页面进度条对象（可选），用于更新页面处理进度

    Returns:
        dict: 处理结果
    """
    # 步骤1: 记录线程开始处理的日志信息
    # TODO[SCR-7 用户中止]: 在线程层预留 KeyboardInterrupt 捕获与优雅收尾（入口也捕获）
    logger.info(format_thread_start(thread_id, start_page, end_page))

    # 步骤2: 在线程中创建独立的 playwright 实例（确保线程安全）
    with sync_playwright() as playwright:
        # 步骤3: 从配置中读取抓取任务配置（包含浏览器配置）
        scraper_config = config.get("scraper", {})
        headless = scraper_config.get("headless", True)
        slow_mo = scraper_config.get("slow_mo", 500)
        # TODO[SCR-8 重试参数接入]: 读取 retry_max/backoff 参数，用于导航/翻页/保存重试
        # TODO[SCR-9 浏览器重建]: 读取 browser_retry_max，用于连接断开后的有限重建


        # 步骤4: 使用统一browser工具初始化浏览器实例
        browser = create_browser(playwright, headless=headless, slow_mo=slow_mo)

        # 步骤5: 创建浏览器上下文，配置视口、User-Agent、语言环境等参数
        user_agent = scraper_config.get("user_agent")
        context = create_browser_context(
            browser,
            viewport_width=scraper_config.get("viewport_width", 1920),
            viewport_height=scraper_config.get("viewport_height", 1080),
            user_agent=user_agent if user_agent else None,  # type: ignore
            locale=scraper_config.get("locale", "zh-CN"),
            timezone_id=scraper_config.get("timezone", "Asia/Shanghai"),
            permissions=scraper_config.get("permissions", ["geolocation"]),
        )


        try:
            # 步骤6: 从配置中读取目标URL和保存目录（路径已在 config.py 中处理为绝对路径的 Path 对象）
            target_url = scraper_config.get("target_url", "")
            save_dir = scraper_config.get("save_dir")
            page_timeout = scraper_config.get("page_timeout", 30) * 1000  # 转换为毫秒


            # 步骤7: 创建浏览器页面对象
            page = create_browser_page(context)

            # 步骤8: 导航到详情页（目标URL）
            detail_page = navigate_to_detail_page(page, target_url)
            # TODO[SCR-10 导航重试]: 导航失败时按指数退避策略重试；网络错误与目标站错误分类记录


            # 步骤9: 跳转到配置的起始页面
            go_to_next_trial(detail_page, start_page)
            # TODO[SCR-11 翻页重试]: 连续翻页失败达阈值后重建上下文/页面并续跑


            # 步骤10: 计算总页面数和初始化处理计数器
            total_pages = end_page - start_page + 1
            processed_count = 0

            # 步骤11: 循环处理每一页（从 start_page 到 end_page）
            for i in range(start_page, end_page + 1):
                try:
                    # 步骤12: 处理单个页面（提取文件名、保存文件）
                    success = process_single_page(
                        detail_page,
                        i,
                        save_dir,
                        thread_id,
                        start_page,
                        end_page,
                        page_timeout,
                    )

                    # 步骤13: 根据处理结果更新计数器和进度条
                    if success:
                        processed_count += 1
                        # 更新页面进度条（每成功保存一个页面就+1）
                    if pages_pbar:
                        pages_pbar.update(1)
                    if stats is not None:
                        incr_stats(stats, "success", 1)
                    update_pbar_postfix(pages_pbar, stats, pbar_lock)


                    # 步骤14: 如果不是最后一页，跳转到下一页继续处理
                    if i < end_page:
                        try:
                            next_page_num = i + 1
                            go_to_next_trial(detail_page, next_page_num)
                        except Exception as e:  # pylint: disable=broad-except
                            # 跳转失败时记录错误日志，但继续处理，不中断循环
                            logger.warning(
                                f"线程 {thread_id} 跳转到第 {next_page_num} 页失败: {e}，将继续处理"
                            )
                            if stats is not None:
                                incr_stats(stats, "retry", 1)
                            update_pbar_postfix(pages_pbar, stats, pbar_lock, tip="翻页重试")
                            # TODO[SCR-13 翻页冷却]: 失败后短暂 sleep 冷却并尝试刷新再跳转


                except Exception as e:
                    # 捕获所有异常，记录日志
                    processed_count += 1  # 即使失败，也算处理了一页
                    logger.error(f"线程 {thread_id} 处理第 {i} 页时出错: {e}")
                    # TODO[SCR-14 单页重试]: 单页保存失败时可按 retry_max 重试；超过阈值标记失败并继续


                    # 更新页面进度条（即使失败，也算处理了一页）
                    if pages_pbar:
                        pages_pbar.update(1)
                    if stats is not None:
                        incr_stats(stats, "fail", 1)
                    update_pbar_postfix(pages_pbar, stats, pbar_lock, tip="异常")

                    # 检测是否是浏览器连接错误，如果是则立即退出
                    if is_browser_connection_error(e):
                        logger.warning(
                            format_browser_connection_error_exit(
                                thread_id, start_page, end_page, processed_count
                            )
                        )
                        # 将资源设为 None，避免 finally 块中的清理操作阻塞
                        # 因为连接已关闭，清理操作可能会阻塞
                        page = None
                        context = None
                        browser = None
                        logger.info(format_browser_resources_cleared(thread_id))
                        result = {
                            "thread_id": thread_id,
                            "start_page": start_page,
                            "end_page": end_page,
                            "total_processed": processed_count,
                            "status": "browser_connection_error",
                        }
                        logger.info(format_result_built(thread_id))
                        return result
                        # TODO[SCR-15 断连续跑]: 调用方可在更高层按 browser_retry_max 重建后继续该区间

                    # 其他异常，跳过当前页面继续处理
                    continue

            # 步骤21: 构建处理结果字典，包含线程ID、页面范围、处理数量等
            result = {
                "thread_id": thread_id,
                "start_page": start_page,
                "end_page": end_page,
                "total_processed": processed_count,
                "status": "completed",
            }
            # TODO[SCR-16 区间摘要]: 返回成功/失败/重试次数统计，便于全局汇总与对账


            # 步骤22: 记录线程完成处理的日志信息
            logger.info(format_thread_complete(thread_id, processed_count, total_pages))
            return result

        finally:
            # 步骤23: 清理浏览器资源（关闭页面、上下文和浏览器，释放系统资源）
            # 注意：如果检测到连接错误，清理可能会失败，但不影响函数返回
            try:
                cleanup_browser_resources(browser, context, page, thread_id, logger)
            except Exception as cleanup_error:
                # 清理过程中的异常不应该阻止函数返回
                logger.warning(
                    format_cleanup_browser_resources_error(thread_id, cleanup_error)
                )
            # TODO[SCR-17 资源指标]: 记录清理耗时与失败率，辅助稳定性评估

