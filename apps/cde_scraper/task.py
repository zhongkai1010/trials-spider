"""CDE 数据抓取任务处理模块

提供线程级别的页面处理逻辑，包括页面抓取、文件保存等功能。

本模块是 CDE 数据抓取程序的核心任务处理模块，负责：
- 浏览器资源的创建和管理（使用上下文管理器确保资源正确释放）
- 页面导航和数据抓取
- HTML 文件保存
- 错误处理和重试机制
- 进度条更新
- 优雅的中断处理（支持 Ctrl+C）

主要函数：
    execute_task: 执行具体的抓取任务，处理指定范围内的页面

使用示例：
    基本用法（在 run.py 中调用）：

    >>> import logging
    >>> import threading
    >>> from task import execute_task
    >>>
    >>> # 准备配置
    >>> scraper_config = {
    ...     "target_url": "https://example.com",
    ...     "save_dir": Path("./data/html"),
    ...     "page_timeout": 60000,
    ...     "max_retries": 10,
    ...     "max_refresh_retries": 2,
    ...     "filename_retry_limit": 3,
    ... }
    >>>
    >>> # 创建日志对象和关闭事件
    >>> logger = logging.getLogger(__name__)
    >>> shutdown_event = threading.Event()
    >>>
    >>> # 执行任务（处理第 1 到第 10 页）
    >>> execute_task(
    ...     worker_id=1,
    ...     start_index=1,
    ...     end_index=10,
    ...     scraper_config=scraper_config,
    ...     shutdown_event=shutdown_event,
    ...     logger=logger,
    ... )

注意事项：
    - 本模块使用 Playwright 进行浏览器自动化操作
    - 浏览器资源通过上下文管理器自动管理，无需手动清理
    - 支持多线程并发执行，每个线程处理不同的页面范围
    - 支持优雅中断，可以通过 shutdown_event 通知线程退出
    - 进度条更新是线程安全的，使用锁保护更新操作
"""

import logging
import os
import sys
import threading
from pathlib import Path
from typing import Any, Dict, Optional, TYPE_CHECKING, cast

from playwright.sync_api import sync_playwright  # type: ignore

if TYPE_CHECKING:
    from tqdm import tqdm as TqdmType

# 必须在导入 common 包之前添加项目根目录到 sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from common.browser import (
    create_browser_context_from_config,
    create_browser_page,
    is_browser_connection_error,
)
from utils.browser import browser_resource_manager

from utils.page import navigate_to_detail_page, go_to_next_trial, process_single_page
from utils.log import (
    format_task_range_start,
    format_task_range_complete,
    format_task_range_interrupted,
    format_shutdown_signal_detected,
    format_page_none_error,
    format_page_process_error,
    format_browser_connection_error,
    format_task_end,
    format_unhandled_exception,
)
from utils.progress import update_progress_bar
from utils.constants import (
    ScraperConfig,
    TASK_STATUS_COMPLETED,
    TASK_STATUS_USER_INTERRUPTED,
    TASK_STATUS_BROWSER_CONNECTION_ERROR,
)


def execute_task(
    worker_id: int,
    start_index: int,
    end_index: int,
    scraper_config: ScraperConfig,
    shutdown_event: threading.Event,
    logger: logging.Logger,
    pages_pbar: Optional["TqdmType"] = None,
    pbar_lock: Optional[threading.Lock] = None,
) -> None:
    """
    执行具体的任务逻辑（浏览器操作）。

    本函数是线程级别的任务执行函数，负责处理指定范围内的页面抓取任务。
    使用 Playwright 进行浏览器自动化，自动管理浏览器资源，支持错误处理和重试。

    执行流程：
        1. 初始化 Playwright 实例
        2. 创建浏览器和上下文（根据配置）
        3. 使用上下文管理器管理资源生命周期
        4. 初始化页面并导航到起始位置
        5. 循环处理范围内的每一页：
           - 检查中断信号
           - 验证页面对象有效性
           - 处理单个页面（保存 HTML 文件）
           - 更新进度条
           - 导航到下一页
        6. 记录最终状态和统计信息
        7. 自动清理浏览器资源（通过上下文管理器）

    Args:
        worker_id: 工作线程 ID，用于日志标识和资源管理
        start_index: 起始位置（包含），页面编号的起始值
        end_index: 结束位置（包含），页面编号的结束值
        scraper_config: 抓取任务配置字典，包含以下键：
            - target_url: 目标 URL
            - save_dir: 保存目录（Path 对象）
            - page_timeout: 页面超时时间（毫秒）
            - max_retries: 最大重试次数
            - max_refresh_retries: 最大刷新重试次数
            - filename_retry_limit: 文件名重试限制
        shutdown_event: 关闭事件（threading.Event），用于通知线程退出
        logger: 日志对象，用于记录执行过程
        pages_pbar: tqdm 进度条对象（可选），用于显示进度
        pbar_lock: 进度条更新锁（可选），用于多线程安全更新进度条

    Returns:
        None: 函数不返回值，结果通过日志和进度条展示

    Raises:
        KeyboardInterrupt: 当收到用户中断信号时抛出（会被捕获并优雅退出）
        Exception: 其他未预期的异常会被捕获并记录日志

    示例：
        >>> import logging
        >>> import threading
        >>> from pathlib import Path
        >>> from task import execute_task
        >>>
        >>> logger = logging.getLogger(__name__)
        >>> shutdown_event = threading.Event()
        >>> scraper_config = {
        ...     "target_url": "https://www.chinadrugtrials.org.cn",
        ...     "save_dir": Path("./data/html"),
        ...     "page_timeout": 60000,
        ...     "max_retries": 10,
        ...     "max_refresh_retries": 2,
        ...     "filename_retry_limit": 3,
        ... }
        >>>
        >>> # 执行任务：处理第 1 到第 5 页
        >>> execute_task(
        ...     worker_id=1,
        ...     start_index=1,
        ...     end_index=5,
        ...     scraper_config=scraper_config,
        ...     shutdown_event=shutdown_event,
        ...     logger=logger,
        ... )

    注意事项：
        - 函数使用上下文管理器自动管理浏览器资源，无需手动清理
        - 支持通过 shutdown_event 优雅中断执行
        - 进度条更新是线程安全的（如果提供了 pbar_lock）
        - 浏览器连接错误会自动检测并通知所有线程退出
    """
    logger.info(format_task_range_start(worker_id, start_index, end_index))

    # 步骤1: 初始化 Playwright 实例
    logger.debug("线程 %d - 步骤1开始: 初始化 Playwright 实例", worker_id)
    with sync_playwright() as playwright:
        # 步骤2: 使用配置创建浏览器和上下文
        logger.debug("线程 %d - 步骤2开始: 使用配置创建浏览器和上下文", worker_id)
        # 类型转换：ScraperConfig TypedDict 在运行时就是 Dict，与函数签名兼容
        browser, context = create_browser_context_from_config(
            playwright, cast(Dict[str, Any], scraper_config)
        )
        logger.debug("线程 %d - 步骤2完成: 浏览器和上下文创建成功", worker_id)

        # 步骤3: 初始化页面、结果和统计变量
        logger.debug("线程 %d - 步骤3开始: 初始化页面、结果和统计变量", worker_id)
        page = None
        processed_count = 0
        success_count = 0
        fail_count = 0
        total_pages = end_index - start_index + 1
        logger.debug(
            "线程 %d - 步骤3完成: 变量初始化完成，总页数 = %d", worker_id, total_pages
        )

        # 步骤4: 使用上下文管理器管理浏览器资源，确保资源最终被清理
        logger.debug("线程 %d - 步骤4开始: 使用上下文管理器管理浏览器资源", worker_id)
        with browser_resource_manager(
            browser, context, page, worker_id, start_index, end_index, logger
        ):
            # 步骤5: 主逻辑 try...except 块，处理业务逻辑和异常
            try:
                # 步骤5.1: 页面初始化与导航
                logger.debug("线程 %d - 步骤5.1开始: 页面初始化与导航", worker_id)
                target_url = scraper_config.get("target_url", "")
                save_dir = scraper_config.get("save_dir", Path("."))
                page_timeout = scraper_config.get("page_timeout", 60000)

                page = create_browser_page(context)
                detail_page = navigate_to_detail_page(page, target_url, logger)
                go_to_next_trial(
                    detail_page,
                    start_index,
                    logger,
                    max_retries=scraper_config.get("max_retries", 10),
                    max_refresh_retries=scraper_config.get("max_refresh_retries", 2),
                    shutdown_event=shutdown_event,
                )
                logger.debug(
                    "线程 %d - 步骤5.1完成: 页面初始化完成，已导航到起始位置（第 %d 页）",
                    worker_id,
                    start_index,
                )

                # 步骤6: 循环处理指定范围内的每一页
                logger.info(
                    "线程 %d - 步骤6开始: 开始循环处理页面，范围: %d - %d",
                    worker_id,
                    start_index,
                    end_index,
                )
                for i in range(start_index, end_index + 1):
                    # 步骤6.1: 检查外部中断信号
                    if shutdown_event.is_set():
                        logger.warning(
                            format_shutdown_signal_detected(
                                worker_id, start_index, end_index
                            )
                        )
                        break

                    # 步骤6.2: 验证页面对象是否有效
                    if detail_page is None:
                        logger.error(
                            format_page_none_error(worker_id, start_index, end_index, i)
                        )
                        processed_count += 1
                        fail_count += 1
                        # 更新进度条
                        update_progress_bar(pages_pbar, pbar_lock)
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
                            filename_retry_limit=scraper_config.get(
                                "filename_retry_limit", 3
                            ),
                            shutdown_event=shutdown_event,
                        )
                        processed_count += 1
                        if bool(page_result):
                            success_count += 1
                        else:
                            fail_count += 1

                        # 更新进度条
                        update_progress_bar(pages_pbar, pbar_lock)

                        # 步骤6.4: 导航到下一页
                        if i < end_index:
                            go_to_next_trial(
                                detail_page,
                                i + 1,
                                logger,
                                max_retries=scraper_config.get("max_retries", 10),
                                max_refresh_retries=scraper_config.get(
                                    "max_refresh_retries", 2
                                ),
                                shutdown_event=shutdown_event,
                            )

                    except KeyboardInterrupt:
                        logger.warning(
                            format_shutdown_signal_detected(
                                worker_id, start_index, end_index
                            )
                        )
                        break
                    except Exception as e:
                        processed_count += 1
                        fail_count += 1
                        logger.error(
                            format_page_process_error(
                                worker_id, start_index, end_index, i, e
                            )
                        )

                        # 更新进度条
                        update_progress_bar(pages_pbar, pbar_lock)

                        # 步骤6.5: 处理浏览器连接断开的致命错误
                        if is_browser_connection_error(e):
                            logger.warning(
                                format_browser_connection_error(
                                    worker_id, start_index, end_index
                                )
                            )
                            # 标记浏览器相关资源失效，避免后续清理时报错
                            browser = None
                            context = None
                            page = None
                            # 通知线程池中的所有任务尽快退出
                            shutdown_event.set()
                            break
                logger.info(
                    "线程 %d - 步骤6完成: 页面循环处理完成，已处理 %d/%d 页",
                    worker_id,
                    processed_count,
                    total_pages,
                )

            # 步骤7: 捕获顶层中断和异常
            except KeyboardInterrupt:
                logger.warning(
                    format_shutdown_signal_detected(worker_id, start_index, end_index)
                )

            except Exception as e:
                logger.error(
                    format_unhandled_exception(worker_id, start_index, end_index, e),
                    exc_info=True,
                )
                fail_count += total_pages - processed_count
                processed_count = total_pages

            # 步骤8: 记录最终状态日志
            finally:
                # 步骤8.1: 确定最终状态
                logger.debug("线程 %d - 步骤8.1开始: 确定最终状态", worker_id)
                is_interrupted = shutdown_event.is_set() or (
                    processed_count < total_pages
                )
                status = (
                    TASK_STATUS_USER_INTERRUPTED
                    if is_interrupted and browser is not None
                    else TASK_STATUS_COMPLETED
                )
                if browser is None:
                    status = TASK_STATUS_BROWSER_CONNECTION_ERROR
                logger.debug("线程 %d - 步骤8.1完成: 最终状态 = %s", worker_id, status)

                # 步骤8.2: 记录最终状态日志
                logger.debug("线程 %d - 步骤8.2开始: 记录最终状态日志", worker_id)
                if status == TASK_STATUS_USER_INTERRUPTED:
                    logger.warning(
                        format_task_range_interrupted(
                            worker_id,
                            start_index,
                            end_index,
                            processed_count,
                            total_pages,
                        )
                    )
                elif status == TASK_STATUS_COMPLETED:
                    logger.info(
                        format_task_range_complete(
                            worker_id,
                            start_index,
                            end_index,
                            processed_count,
                            success_count,
                            fail_count,
                        )
                    )
                logger.debug("线程 %d - 步骤8.2完成: 最终状态日志记录完成", worker_id)
        logger.debug(
            "线程 %d - 步骤4完成: 浏览器资源已通过上下文管理器自动清理", worker_id
        )

    logger.info(format_task_end(worker_id, start_index, end_index, processed_count))
