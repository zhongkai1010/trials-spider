"""CDE 数据抓取任务处理模块

提供线程级别的页面处理逻辑，包括页面抓取、文件保存等功能。
"""

import configparser
import logging
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, Optional

from playwright.sync_api import sync_playwright  # type: ignore

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from common.browser import (
    create_browser,
    create_browser_context,
    create_browser_page,
    cleanup_browser_resources,
    is_browser_connection_error,
)

from utils.page import navigate_to_detail_page, go_to_next_trial, process_single_page


def execute_task(
    worker_id: int,
    start_index: int,
    end_index: int,
    config: configparser.ConfigParser,
    shutdown_event: threading.Event,
    logger: logging.Logger,
    pages_pbar: Optional[Any] = None,
    pbar_lock: Optional[threading.Lock] = None,
) -> None:
    """
    执行具体的任务逻辑（浏览器操作）。

    Args:
        worker_id: 工作线程 ID
        start_index: 起始位置（包含）
        end_index: 结束位置（包含）
        config: 配置对象
        shutdown_event: 关闭事件，用于通知线程退出
        logger: 日志对象
    """
    logger.info(
        "线程 %s 范围[%s-%s] 开始执行",
        worker_id,
        start_index,
        end_index,
    )

    # 步骤1: 初始化 Playwright 实例
    with sync_playwright() as playwright:
        # 步骤2: 初始化浏览器资源 (browser, context)
        headless = config.getboolean("browser", "headless", fallback=True)
        slow_mo = config.getint("browser", "slow_mo", fallback=500)

        browser = create_browser(playwright, headless=headless, slow_mo=slow_mo)
        context = create_browser_context(
            browser,
            viewport_width=1920,
            viewport_height=1080,
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
            permissions=["geolocation"],
        )

        # 步骤3: 初始化页面、结果和统计变量
        page = None
        processed_count = 0
        success_count = 0
        fail_count = 0
        total_pages = end_index - start_index + 1

        # 步骤4: 主逻辑 try...finally 块，确保资源最终被清理
        try:
            # 步骤5: 页面初始化与导航
            target_url = config.get("browser", "target_url", fallback="")
            save_dir_str = config.get("task", "save_dir", fallback="")
            save_dir = Path(save_dir_str) if save_dir_str else Path(".")
            page_timeout = config.getint("browser", "page_timeout", fallback=60) * 1000

            page = create_browser_page(context)
            detail_page = navigate_to_detail_page(page, target_url, logger)
            go_to_next_trial(
                detail_page, start_index, logger, shutdown_event=shutdown_event
            )

            # 步骤6: 循环处理指定范围内的每一页
            for i in range(start_index, end_index + 1):
                # 步骤6.1: 检查外部中断信号
                if shutdown_event.is_set():
                    logger.warning(
                        "线程 %s 范围[%s-%s] 检测到关闭信号，正在退出...",
                        worker_id,
                        start_index,
                        end_index,
                    )
                    break

                # 步骤6.2: 验证页面对象是否有效
                if detail_page is None:
                    logger.error(
                        "线程 %s 范围[%s-%s] 页面对象为 None，无法处理第 %s 页，跳过",
                        worker_id,
                        start_index,
                        end_index,
                        i,
                    )
                    processed_count += 1
                    fail_count += 1
                    # 更新进度条
                    if pages_pbar is not None:
                        if pbar_lock is not None:
                            with pbar_lock:
                                pages_pbar.update(1)
                        else:
                            pages_pbar.update(1)
                    continue

                # 步骤6.3: 处理单个页面（包含内部的异常处理）
                try:
                    page_result = process_single_page(
                        detail_page,
                        i,
                        save_dir,
                        worker_id,
                        start_index,
                        end_index,
                        page_timeout,
                        logger,
                        filename_retry_limit=3,
                        shutdown_event=shutdown_event,
                    )
                    processed_count += 1
                    if bool(page_result):
                        success_count += 1
                    else:
                        fail_count += 1

                    # 更新进度条
                    if pages_pbar is not None:
                        if pbar_lock is not None:
                            with pbar_lock:
                                pages_pbar.update(1)
                        else:
                            pages_pbar.update(1)

                    # 步骤6.4: 导航到下一页
                    if i < end_index:
                        go_to_next_trial(
                            detail_page, i + 1, logger, shutdown_event=shutdown_event
                        )

                except KeyboardInterrupt:
                    logger.warning(
                        "线程 %s 范围[%s-%s] 收到用户中断信号，当前页(%s)处理完成后退出",
                        worker_id,
                        start_index,
                        end_index,
                        i,
                    )
                    break
                except Exception as e:
                    processed_count += 1
                    fail_count += 1
                    logger.error(
                        "线程 %s 范围[%s-%s] 处理第 %s 页时出错: %s",
                        worker_id,
                        start_index,
                        end_index,
                        i,
                        e,
                    )

                    # 更新进度条
                    if pages_pbar is not None:
                        if pbar_lock is not None:
                            with pbar_lock:
                                pages_pbar.update(1)
                        else:
                            pages_pbar.update(1)

                    # 步骤6.5: 处理浏览器连接断开的致命错误
                    if is_browser_connection_error(e):
                        logger.warning(
                            "线程 %s 范围[%s-%s] 检测到浏览器连接错误，通知所有线程退出",
                            worker_id,
                            start_index,
                            end_index,
                        )
                        # 标记浏览器相关资源失效，避免后续清理时报错
                        browser = None
                        context = None
                        page = None
                        # 通知线程池中的所有任务尽快退出
                        shutdown_event.set()
                        break

        # 步骤7: 捕获顶层中断和异常
        except KeyboardInterrupt:
            logger.warning(
                "线程 %s 范围[%s-%s] 收到用户中断信号，正在优雅退出",
                worker_id,
                start_index,
                end_index,
            )

        except Exception as e:
            logger.error(
                "线程 %s 范围[%s-%s] 发生未处理的异常: %s",
                worker_id,
                start_index,
                end_index,
                e,
                exc_info=True,
            )
            fail_count += total_pages - processed_count
            processed_count = total_pages

        # 步骤8: 兜底清理与结果构建
        finally:
            # 步骤8.1: 确定最终状态
            is_interrupted = shutdown_event.is_set() or (processed_count < total_pages)
            status = (
                "user_interrupted"
                if is_interrupted and browser is not None
                else "completed"
            )
            if browser is None:
                status = "browser_connection_error"

            # 步骤8.2: 记录最终状态日志
            if status == "user_interrupted":
                logger.warning(
                    "线程 %s 范围[%s-%s] 因用户中断退出: 已完成 %s/%s 页",
                    worker_id,
                    start_index,
                    end_index,
                    processed_count,
                    total_pages,
                )
            elif status == "completed":
                logger.info(
                    "线程 %s 范围[%s-%s] 完成处理: 成功 %s, 失败 %s, 总计 %s",
                    worker_id,
                    start_index,
                    end_index,
                    success_count,
                    fail_count,
                    processed_count,
                )

            # 步骤8.3: 清理浏览器资源（仅在浏览器仍然有效时执行）
            cleanup_start_time = time.time()
            if browser or context or page:
                try:
                    cleanup_browser_resources(browser, context, page, worker_id, logger)
                except Exception as cleanup_error:
                    logger.warning(
                        "线程 %s 范围[%s-%s] 清理浏览器资源时发生异常: %s",
                        worker_id,
                        start_index,
                        end_index,
                        cleanup_error,
                    )

            # 步骤8.4: 记录清理耗时
            cleanup_duration_ms = int((time.time() - cleanup_start_time) * 1000)
            if cleanup_duration_ms > 1000:
                logger.warning(
                    "线程 %s 范围[%s-%s] 资源清理耗时较长: %sms",
                    worker_id,
                    start_index,
                    end_index,
                    cleanup_duration_ms,
                )

    logger.info(
        "线程 %s 范围[%s-%s] 结束线程，共处理 %s 个",
        worker_id,
        start_index,
        end_index,
        processed_count,
    )
