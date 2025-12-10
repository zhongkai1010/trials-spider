"""浏览器资源管理工具模块

提供浏览器资源的上下文管理器，确保资源正确释放。
"""

import logging
import time
from contextlib import contextmanager
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Browser, BrowserContext, Page

from common.browser import cleanup_browser_resources
from utils.log import (
    format_cleanup_browser_resources_error,
    format_cleanup_duration_warning,
)


@contextmanager
def browser_resource_manager(
    browser: Optional["Browser"],
    context: Optional["BrowserContext"],
    page: Optional["Page"],
    worker_id: int,
    start_index: int,
    end_index: int,
    logger: logging.Logger,
):
    """
    浏览器资源上下文管理器。

    自动管理浏览器资源的生命周期，确保在退出时正确清理资源。
    记录清理耗时，并在清理过程中捕获和处理异常。

    Args:
        browser: 浏览器对象（可能为 None）
        context: 浏览器上下文对象（可能为 None）
        page: 页面对象（可能为 None）
        worker_id: 工作线程 ID
        start_index: 起始位置（用于日志）
        end_index: 结束位置（用于日志）
        logger: 日志记录器

    Yields:
        Tuple[Optional[Browser], Optional[BrowserContext], Optional[Page]]:
            浏览器资源元组 (browser, context, page)

    Example:
        >>> with browser_resource_manager(browser, context, page, worker_id, start_index, end_index, logger) as (b, c, p):
        ...     # 使用浏览器资源
        ...     pass
        # 退出时自动清理资源
    """
    try:
        yield (browser, context, page)
    finally:
        # 清理浏览器资源（仅在资源存在时执行）
        cleanup_start_time = time.time()
        if browser or context or page:
            try:
                cleanup_browser_resources(browser, context, page, worker_id, logger)
            except Exception as cleanup_error:
                logger.warning(
                    format_cleanup_browser_resources_error(
                        worker_id, start_index, end_index, cleanup_error
                    )
                )

        # 记录清理耗时
        cleanup_duration_ms = int((time.time() - cleanup_start_time) * 1000)
        if cleanup_duration_ms > 1000:
            logger.warning(
                format_cleanup_duration_warning(
                    worker_id, start_index, end_index, cleanup_duration_ms
                )
            )
