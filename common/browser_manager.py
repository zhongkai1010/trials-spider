"""BrowserManager - 浏览器生命周期管理器

提供浏览器的创建、使用和安全关闭的上下文管理，封装 Playwright 的复杂操作。

使用示例：
    with BrowserManager(playwright, config, target_url) as manager:
        page = manager.page
        # 使用 page 进行操作
        
    # 退出 with 块后，浏览器自动关闭
"""

from typing import Optional, Tuple

from playwright.sync_api import Browser, BrowserContext, Page, Playwright

from common.browser_sync import close_browser, create_browser, create_browser_context, create_browser_page


class BrowserManager:
    """浏览器管理器 - 提供上下文管理器接口管理浏览器生命周期"""

    def __init__(
        self,
        playwright: Playwright,
        browser_config,
        target_url: str,
        timeout_ms: int = 60000,
    ):
        """
        Args:
            playwright: Playwright 实例
            browser_config: 浏览器配置对象（需符合 BrowserConfig 接口）
            target_url: 目标 URL
            timeout_ms: 超时时间（毫秒）
        """
        self.playwright = playwright
        self.browser_config = browser_config
        self.target_url = target_url
        self.timeout_ms = timeout_ms
        
        # 浏览器实例
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        
    @property
    def browser(self) -> Optional[Browser]:
        """获取浏览器实例"""
        return self._browser
    
    @property
    def context(self) -> Optional[BrowserContext]:
        """获取浏览器上下文"""
        return self._context
    
    @property
    def page(self) -> Optional[Page]:
        """获取页面实例"""
        return self._page
    
    def _init_browser(self):
        """初始化浏览器"""
        self._browser = create_browser(self.playwright, self.browser_config)
        self._context = create_browser_context(self._browser, self.browser_config)
        self._page = create_browser_page(self._context)
        self._page.set_default_timeout(self.timeout_ms)
        self._page.goto(self.target_url, timeout=self.timeout_ms)
        self._page.wait_for_load_state("domcontentloaded", timeout=self.timeout_ms)
        self._page.wait_for_load_state("networkidle", timeout=self.timeout_ms)
    
    def _close_browser(self):
        """安全关闭浏览器"""
        close_browser(self._browser, self._context)
        self._browser = None
        self._context = None
        self._page = None
    
    def __enter__(self) -> "BrowserManager":
        """进入上下文，初始化浏览器"""
        self._init_browser()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """退出上下文，关闭浏览器"""
        self._close_browser()
        # 不处理异常，让上层处理
        return False
    
    def restart(self) -> None:
        """重启浏览器（关闭并重新打开）"""
        self._close_browser()
        self._init_browser()
