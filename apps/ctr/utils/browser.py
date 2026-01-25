"""浏览器资源管理。"""

import logging
from contextlib import contextmanager
from typing import TYPE_CHECKING, Optional

from common.browser import cleanup_browser_resources

from utils.log import format_cleanup_browser_resources_error

if TYPE_CHECKING:
    from playwright.sync_api import Browser, BrowserContext, Page


@contextmanager
def browser_resource_manager(
    browser: Optional["Browser"],
    context: Optional["BrowserContext"],
    page: Optional["Page"],
    thread_id: int,
    logger: logging.Logger,
):
    """浏览器资源上下文管理器。"""
    try:
        yield (browser, context, page)
    finally:
        if browser or context or page:
            try:
                cleanup_browser_resources(browser, context, page, thread_id, logger)
            except (RuntimeError, AttributeError, ConnectionError) as e:
                logger.warning(format_cleanup_browser_resources_error(thread_id, e))
            except Exception as e:
                logger.warning(format_cleanup_browser_resources_error(thread_id, e))
