"""BrowserManager - 浏览器生命周期管理器

提供浏览器的创建、使用和安全关闭的上下文管理，封装 Playwright 的复杂操作。

使用示例：
    with BrowserManager(playwright, config, target_url) as manager:
        page = manager.page
        # 使用 page 进行操作

    # 退出 with 块后，浏览器自动关闭
"""

from __future__ import annotations

from playwright.sync_api import Browser, BrowserContext, Page, Playwright

from common.browser_config import BrowserConfig
from common.browser_sync import close_browser, create_browser, create_browser_context, create_browser_page


class BrowserManager:
    """浏览器管理器 - 提供上下文管理器接口管理浏览器生命周期"""

    def __init__(
        self,
        playwright: Playwright,
        browser_config: BrowserConfig,
        target_url: str,
        timeout_ms: int = 60000,
    ) -> None:
        """初始化浏览器生命周期参数。

        Args:
            playwright: Playwright 实例。
            browser_config: 浏览器配置对象。
            target_url: 首次打开的目标 URL。
            timeout_ms: 页面操作超时时间（毫秒）。
        """
        self.playwright = playwright
        self.browser_config = browser_config
        self.target_url = target_url
        self.timeout_ms = timeout_ms

        # 生命周期资源由上下文入口创建，退出时统一释放
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None

    @property
    def browser(self) -> Browser | None:
        """获取当前浏览器实例。"""
        return self._browser

    @property
    def context(self) -> BrowserContext | None:
        """获取当前浏览器上下文。"""
        return self._context

    @property
    def page(self) -> Page | None:
        """获取当前页面实例。"""
        return self._page

    def __enter__(self) -> BrowserManager:
        """进入上下文，初始化浏览器。"""
        # 进入业务块前完成浏览器、上下文和首页初始化
        self._init_browser()
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> bool:
        """退出上下文，关闭浏览器。"""
        # 无论业务是否异常，退出时都释放 Playwright 资源
        self._close_browser()
        # 不处理异常，让上层处理
        return False

    def restart(self) -> None:
        """重启浏览器（关闭并重新打开）。"""
        # 先释放旧资源，避免上下文残留影响新页面
        self._close_browser()
        # 按构造参数重新创建浏览器并打开目标 URL
        self._init_browser()

    def _init_browser(self) -> None:
        """初始化浏览器、上下文和目标页面。"""
        # 创建浏览器实例，使用公共同步封装统一指纹参数
        self._browser = create_browser(self.playwright, self.browser_config)
        # 创建隔离上下文，保证页面指纹脚本和权限配置生效
        self._context = create_browser_context(self._browser, self.browser_config)
        # 创建首个页面，后续业务通过 page 属性复用
        self._page = create_browser_page(self._context)
        # 将管理器超时覆盖到页面级默认超时
        self._page.set_default_timeout(self.timeout_ms)
        # 打开目标页面，保证进入业务块时页面已经可操作
        self._page.goto(self.target_url, timeout=self.timeout_ms)
        # 等待 DOM 可用，满足大多数页面元素定位需求
        self._page.wait_for_load_state("domcontentloaded", timeout=self.timeout_ms)
        # 等待网络静默，兼容依赖异步资源加载的旧调用方
        self._page.wait_for_load_state("networkidle", timeout=self.timeout_ms)

    def _close_browser(self) -> None:
        """安全关闭浏览器并清空本地引用。"""
        # 统一走 browser_sync.close_browser，忽略关闭过程中的非关键异常
        close_browser(self._browser, self._context)
        # 清空引用，避免重启后误用已经关闭的对象
        self._browser = None
        self._context = None
        self._page = None
