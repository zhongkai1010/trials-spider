"""浏览器操作工具模块（异步）

基于 common.browser 的异步版本，使用 Playwright async_api。提供浏览器和页面的创建、
管理，以及 URL/页码验证、资源管理、错误处理等。纯辅助函数（无 I/O）从 common.browser 复用。
"""

from typing import Any, Dict, List, Optional, Tuple

from playwright.async_api import BrowserContext, Page, Playwright
from playwright.async_api import Browser

from common.browser import BrowserConfig, ANTIDETECT_INIT_SCRIPT


# ---------------------------------------------------------------------------
# 浏览器与上下文创建（异步）
# ---------------------------------------------------------------------------


def _dict_to_browser_config(config: Dict[str, Any]) -> BrowserConfig:
    """将通用配置字典转换为 BrowserConfig 对象。"""
    return BrowserConfig(
        headless=config.get("headless", True),
        slow_mo=config.get("slow_mo", 500),
        page_timeout=config.get("page_timeout", 60000),
        viewport_width=config.get("viewport_width", 1920),
        viewport_height=config.get("viewport_height", 1080),
        locale=config.get("locale", "zh-CN"),
        timezone=config.get("timezone", "Asia/Shanghai"),
        permissions=config.get("permissions", ["geolocation"]),
    )


async def _create_browser_async_with_config(playwright: Playwright, browser_config: BrowserConfig) -> "Browser":
    """使用 BrowserConfig 创建浏览器实例（异步）。"""
    return await playwright.chromium.launch(
        headless=browser_config.headless,
        slow_mo=browser_config.slow_mo,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--disable-setuid-sandbox",
        ],
    )


async def create_browser_async(playwright: Playwright, headless: bool = True, slow_mo: int = 500) -> "Browser":
    """创建浏览器实例（异步）。

    对外仍接受 headless/slow_mo 参数，内部统一转换为 BrowserConfig。
    """
    browser_config = BrowserConfig(headless=headless, slow_mo=slow_mo)
    return await _create_browser_async_with_config(playwright, browser_config)


async def _create_browser_context_async_with_config(
    browser: "Browser",
    browser_config: BrowserConfig,
    user_agent: Optional[str] = None,
    geolocation: Optional[Dict] = None,
    browser_version: Optional[str] = None,
    os_platform: Optional[str] = None,
) -> BrowserContext:
    """基于 BrowserConfig 创建浏览器上下文（隐私模式，异步）。"""
    permissions = browser_config.permissions or ["geolocation"]

    if user_agent is None:
        browser_version = browser_version or "120.0.0.0"
        os_platform = os_platform or "Windows NT 10.0; Win64; x64"
        user_agent = (
            f"Mozilla/5.0 ({os_platform}) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{browser_version} Safari/537.36"
        )

    context_options: Dict[str, Any] = {
        "viewport": {"width": browser_config.viewport_width, "height": browser_config.viewport_height},
        "user_agent": user_agent,
        "locale": browser_config.locale,
        "timezone_id": browser_config.timezone,
        "permissions": permissions,
        "java_script_enabled": True,
        "accept_downloads": True,
    }
    if geolocation is not None:
        context_options["geolocation"] = geolocation

    context = await browser.new_context(**context_options)

    # CDP 注入（与 common.browser 同步版本一致）
    try:
        temp_page = await context.new_page()
        cdp_session = getattr(temp_page.context, "_cdp_session", None)
        if cdp_session:
            cdp_session.send(
                "Page.addScriptToEvaluateOnNewDocument",
                {
                    "source": """
                    (function() {
                        Object.defineProperty(navigator, 'webdriver', {
                            get: () => false, configurable: true, enumerable: false
                        });
                        try {
                            delete navigator.__proto__.webdriver;
                            delete navigator.webdriver;
                        } catch(e) {}
                        Object.defineProperty(document, '$cdc_', { get: () => undefined, configurable: true });
                        Object.defineProperty(document, '$chrome_asyncScriptInfo', { get: () => undefined, configurable: true });
                    })();
                    """
                },
            )
        await temp_page.close()
    except Exception:
        # CDP 注入失败时不影响后续流程
        pass

    await context.add_init_script(ANTIDETECT_INIT_SCRIPT)
    return context


async def create_browser_context_async(
    browser: "Browser",
    viewport_width: int = 1920,
    viewport_height: int = 1080,
    user_agent: Optional[str] = None,
    locale: str = "zh-CN",
    timezone_id: str = "Asia/Shanghai",
    permissions: Optional[List[str]] = None,
    geolocation: Optional[Dict] = None,
    browser_version: Optional[str] = None,
    os_platform: Optional[str] = None,
) -> BrowserContext:
    """创建浏览器上下文（隐私模式，异步）。

    兼容原有签名，内部统一转换为 BrowserConfig。
    """
    browser_config = BrowserConfig(
        viewport_width=viewport_width,
        viewport_height=viewport_height,
        locale=locale,
        timezone=timezone_id,
        permissions=permissions or ["geolocation"],
    )
    return await _create_browser_context_async_with_config(
        browser,
        browser_config=browser_config,
        user_agent=user_agent,
        geolocation=geolocation,
        browser_version=browser_version,
        os_platform=os_platform,
    )


async def create_browser_page_async(context: BrowserContext) -> Page:
    """初始化浏览器页面（异步）。设置与 common.browser.create_browser_page 相同的请求头。"""
    page = await context.new_page()
    await page.set_extra_http_headers(
        {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate, br",
            "Cache-Control": "max-age=0",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-User": "?1",
        }
    )
    return page


async def create_browser_context_from_config_async(
    playwright: Playwright, config: Dict[str, Any]
) -> Tuple["Browser", BrowserContext]:
    """根据配置创建浏览器和上下文（异步）。与 common.browser.create_browser_context_from_config 配置键兼容。"""
    browser_config = _dict_to_browser_config(config)

    browser = await _create_browser_async_with_config(playwright, browser_config)

    user_agent = config.get("user_agent")
    context = await _create_browser_context_async_with_config(
        browser,
        browser_config=browser_config,
        user_agent=user_agent if user_agent else None,
    )
    return browser, context


def get_element_by_selector(page: Page, selector: str):
    """根据选择器获取元素（返回 Locator，使用时需 await loc.count() / loc.text_content() 等）。与 common.browser 一致。"""
    return page.locator(selector)


async def create_context_and_goto_async(
    browser: Any,
    browser_config: Dict[str, Any],
    url: str,
) -> Tuple[Any, Any]:
    """从已有浏览器创建 Context 与 Page，打开 URL（异步）。返回 (context, page)。"""
    context = await create_browser_context_async(
        browser,
        viewport_width=browser_config.get("viewport_width", 1920),
        viewport_height=browser_config.get("viewport_height", 1080),
        locale=browser_config.get("locale", "zh-CN"),
        timezone_id=browser_config.get("timezone", "Asia/Shanghai"),
        permissions=browser_config.get("permissions", ["geolocation"]),
    )
    page = await create_browser_page_async(context)
    page_timeout = browser_config.get("page_timeout", 60000)
    await page.goto(url, wait_until="networkidle", timeout=page_timeout)
    return context, page


# ---------------------------------------------------------------------------
# 暴露给外部模块使用的异步 API
# ---------------------------------------------------------------------------

__all__ = [
    "create_browser_async",
    "create_browser_context_async",
    "create_browser_page_async",
    "create_browser_context_from_config_async",
    "get_element_by_selector",
    "create_context_and_goto_async",
]
