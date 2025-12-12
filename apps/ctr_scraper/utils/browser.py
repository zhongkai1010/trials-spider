"""浏览器资源管理工具模块

提供浏览器资源的上下文管理器，确保资源正确释放。
"""

import logging
from contextlib import contextmanager
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Browser, BrowserContext, Page

from common.browser import cleanup_browser_resources
from utils.log import format_cleanup_browser_resources_error


@contextmanager
def browser_resource_manager(
    browser: Optional["Browser"],
    context: Optional["BrowserContext"],
    page: Optional["Page"],
    thread_id: int,
    logger: logging.Logger,
):
    """
    浏览器资源上下文管理器。

    自动管理浏览器资源的生命周期，确保在退出时正确清理资源。
    在清理过程中捕获和处理异常。

    Args:
        browser: 浏览器对象（可能为 None）
        context: 浏览器上下文对象（可能为 None）
        page: 页面对象（可能为 None）
        thread_id: 线程 ID
        logger: 日志记录器

    Yields:
        Tuple[Optional[Browser], Optional[BrowserContext], Optional[Page]]:
            浏览器资源元组 (browser, context, page)

    Example:
        >>> with browser_resource_manager(browser, context, page, thread_id, logger) as (b, c, p):
        ...     # 使用浏览器资源
        ...     pass
        # 退出时自动清理资源
    """
    try:
        yield (browser, context, page)
    finally:
        # 清理浏览器资源（仅在资源存在时执行）
        if browser or context or page:
            try:
                cleanup_browser_resources(browser, context, page, thread_id, logger)
            except (RuntimeError, AttributeError, ConnectionError) as cleanup_error:
                # 明确的异常类型：运行时错误、属性错误、连接错误
                logger.warning(
                    format_cleanup_browser_resources_error(thread_id, cleanup_error)
                )
            except Exception as cleanup_error:
                # 其他未知异常
                logger.warning(
                    format_cleanup_browser_resources_error(thread_id, cleanup_error)
                )
