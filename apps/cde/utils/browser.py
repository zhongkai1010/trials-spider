"""NMPA 浏览器操作工具。

close_browser / restart_browser 复用 ``common.browser_sync`` 的统一实现，
本模块仅作为 cde worker（1_accepted、2_review 等）的稳定导入入口，
不再重复维护关闭/重启逻辑。
"""

from common.browser_sync import (
    close_browser,
    create_browser,
    create_browser_context,
    create_browser_page,
    managed_sync_playwright,
    playwright_step_guard,
    restart_browser,
)

__all__ = [
    "close_browser",
    "create_browser",
    "create_browser_context",
    "create_browser_page",
    "managed_sync_playwright",
    "playwright_step_guard",
    "restart_browser",
]
